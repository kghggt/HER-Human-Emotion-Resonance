from weights import load_gpt
import torch, torch.nn as nn, numpy as np, json
import torch.nn.functional as F
from transformers import BertConfig, BertModel
from pathlib import Path
from onnxruntime.quantization import quantize_dynamic, QuantType

torch.set_grad_enabled(False)
base = Path('chinese-roberta-wwm-ext-large')


class Encoder(nn.Module):

    def __init__(self, bert, s):
        super().__init__()
        self.bert = bert
        self.register_buffer('w', s['bert_proj.weight'])
        self.register_buffer('b', s['bert_proj.bias'])

    def forward(self, tokens, align):
        hidden = self.bert(tokens.unsqueeze(0), return_dict=False)[0][0]
        proj = F.linear(hidden, self.w, self.b)
        return proj[align]


if __name__ == '__main__':
    s = load_gpt()
    config = BertConfig.from_pretrained(str(base))
    config.num_hidden_layers -= 2
    model = BertModel(config, add_pooling_layer=False).eval()
    state = torch.load(base / 'pytorch_model.bin', map_location='cpu', weights_only=True)
    print(list(state)[:4])
    res = model.load_state_dict(
        {
            k.removeprefix('bert.').replace('.gamma', '.weight').replace('.beta', '.bias'): v
            for k, v in state.items()
        },
        strict=False)
    print(str(res)[:240])
    assert not res.missing_keys
    vocab = json.loads((base / 'tokenizer.json').read_text())['model']['vocab']
    assert vocab['[CLS]'] == 101 and vocab['[SEP]'] == 102
    ref = '不过,既然现在意识到了,还不算晚.'
    tokens = torch.LongTensor([101] + [vocab[c] for c in ref] + [102])
    align = torch.LongTensor(
        [i for i, c in enumerate(ref, 1) for _ in range(1 if c in ',.' else 2)])
    net = Encoder(model, s).eval()
    feat = net(tokens, align)
    feat.numpy().astype('<f4').tofile('model/reference.bin')
    print('features', feat.shape)
    torch.onnx.export(net, (tokens, align),
                      'context.fp.onnx',
                      opset_version=17,
                      input_names=['tokens', 'align'],
                      output_names=['features'],
                      dynamic_axes={
                          'tokens': {
                              0: 'words'
                          },
                          'align': {
                              0: 'phones'
                          },
                          'features': {
                              0: 'phones'
                          }
                      })
    quantize_dynamic('context.fp.onnx',
                     'model/context.onnx',
                     op_types_to_quantize=['MatMul', 'Gemm', 'Gather'],
                     weight_type=QuantType.QInt8,
                     per_channel=False)
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 3
    sess = ort.InferenceSession('model/context.onnx', so, providers=['CPUExecutionProvider'])
    y = sess.run(None, {'tokens': tokens.numpy(), 'align': align.numpy()})[0]
    print('context similarity', F.cosine_similarity(feat, torch.from_numpy(y)).mean())
