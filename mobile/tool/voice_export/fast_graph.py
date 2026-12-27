"""Produce the small accelerated graph for the pinned Alpha 4 public voice pack.

The graph lives alongside semantic.onnx on the phone. The large tensors refer
to their original byte ranges, so users can keep the existing pack unchanged.
"""
from hashlib import sha256
from pathlib import Path
import sys

import onnx
from onnx import helper as h, external_data_helper as external

SOURCE_HASH = "d58ee3e09bc40474f87f8abba5f7f12e7b4de2565a845ff0317961c056328882"


def convert(source, destination):
    data = source.read_bytes()
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("Expected semantic.onnx from HER Voice v1")
    model = onnx.load_model_from_string(data)
    graph = model.graph
    model.opset_import.append(h.make_opsetid("com.microsoft", 1))

    # Reuse each tensor at its exact location in the verified v1 protobuf.
    # Keep small typed attributes inline. Never re-quantize the weights.
    offset = 0
    for weight in graph.initializer:
        blob = weight.raw_data
        if not blob:
            continue
        offset = data.index(blob, offset)
        external.set_external_data(weight, location="semantic.onnx", offset=offset, length=len(blob))
        weight.ClearField("raw_data")
        offset += len(blob)

    assert graph.input[-1].name == "cache" and graph.output[-1].name == "next"
    del graph.input[-1]
    del graph.output[-1]
    for layer in range(24):
        for side in range(2):
            graph.input.append(h.make_tensor_value_info(
                f"kv{layer * 2 + side}", onnx.TensorProto.FLOAT, [1, 16, "past", 32]))
            graph.output.append(h.make_tensor_value_info(
                f"present{layer * 2 + side}", onnx.TensorProto.FLOAT, [1, 16, "full", 32]))

    graph.initializer.extend([
        h.make_tensor("axis0", onnx.TensorProto.INT64, [1], [0]),
        h.make_tensor("maskaxes", onnx.TensorProto.INT64, [2], [0, 1])
    ])
    nodes = [h.make_node("Unsqueeze", ["mask", "maskaxes"], ["bmask"])]
    for node in graph.node:
        if node.name.startswith("/layers.") and node.name.endswith("/Reshape_1"):
            # The v1 projection already includes the Q/K/V biases. Keep its
            # noncausal text prefix, causal audio mask and 16 heads intact.
            layer = int(node.name.split("/")[1].split(".")[1])
            kv = layer * 2
            q, k, v, result = [f"{name}{layer}" for name in "qkvz"]
            projection = f"/layers.{layer}/Gemm_output_0"
            nodes.extend([
                h.make_node("Unsqueeze", [projection, "axis0"], [f"qkv{layer}"]),
                h.make_node("Split", [f"qkv{layer}"], [q, k, v], axis=2),
                h.make_node("MultiHeadAttention",
                            [q, k, v, "", "", "bmask", f"kv{kv}", f"kv{kv + 1}"],
                            [result, f"present{kv}", f"present{kv + 1}"],
                            domain="com.microsoft", num_heads=16),
                h.make_node("Squeeze", [result, "axis0"], [node.output[0]])
            ])
        else:
            nodes.append(node)

    # Remove the old attention subgraphs, Gather and stack operations by
    # following dependencies from the new outputs in reverse topological order.
    live = {o.name for o in graph.output}
    keep = []
    for node in reversed(nodes):
        if live.intersection(node.output):
            live.update(node.input)
            keep.append(node)
    del graph.node[:]
    graph.node.extend(reversed(keep))
    assert sum(n.op_type == "MultiHeadAttention" for n in graph.node) == 24
    assert "cache" not in live
    payload = model.SerializeToString()
    if len(payload) > 1024 * 1024:
        raise ValueError("Unexpected embedded weights")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
    print(destination, len(payload), sha256(payload).hexdigest())


if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
