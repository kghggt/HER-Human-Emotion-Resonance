from weights import load_gpt
import torch, torch.nn as nn, torch.nn.functional as F, math
from onnxruntime.quantization import quantize_dynamic, QuantType

torch.set_grad_enabled(False)


def positions(n, alpha):
    p = torch.arange(n).float()[:, None] * torch.exp(
        -math.log(10000.) / 512 * torch.arange(0, 512, 2).float()[None, :])
    return torch.stack([p.sin(), p.cos()], 2).flatten(1) * alpha


class Block(nn.Module):

    def __init__(self, s):
        super().__init__()
        for name in ('self_attn.in_proj_weight', 'self_attn.in_proj_bias',
                     'self_attn.out_proj.weight', 'self_attn.out_proj.bias', 'linear1.weight',
                     'linear1.bias', 'linear2.weight', 'linear2.bias', 'norm1.weight', 'norm1.bias',
                     'norm2.weight', 'norm2.bias'):
            self.register_buffer(name.replace('.', '_'), s[name])

    def forward(self, x, mask, k0, v0):
        q, k, v = F.linear(x, self.self_attn_in_proj_weight,
                           self.self_attn_in_proj_bias).reshape(-1, 3, 16, 32).permute(1, 2, 0,
                                                                                       3).unbind(0)
        k = torch.cat((k0, k), dim=1)
        v = torch.cat((v0, v), dim=1)
        attn = torch.softmax((q * (32**-.5)) @ k.transpose(1, 2) + mask, -1) @ v
        x = x + F.linear(
            attn.transpose(0, 1).reshape(-1, 512), self.self_attn_out_proj_weight,
            self.self_attn_out_proj_bias)
        x = F.layer_norm(x, (512, ), self.norm1_weight, self.norm1_bias)
        mlp = F.linear(F.relu(F.linear(x, self.linear1_weight, self.linear1_bias)),
                       self.linear2_weight, self.linear2_bias)
        return F.layer_norm(x + mlp, (512, ), self.norm2_weight, self.norm2_bias), k, v


class Semantic(nn.Module):

    def __init__(self, s):
        super().__init__()
        self.register_buffer(
            'lookup',
            torch.cat([
                s['ar_text_embedding.word_embeddings.weight'],
                s['ar_audio_embedding.word_embeddings.weight']
            ]))
        self.register_buffer(
            'positions',
            torch.cat((positions(512, s['ar_text_position.alpha']),
                       positions(1024, s['ar_audio_position.alpha']))))
        self.register_buffer('head', s['ar_predict_layer.weight'])
        self.layers = nn.ModuleList([
            Block({
                k[len(prefix):]: v
                for k, v in s.items() if k.startswith(prefix)
            }) for prefix in ('h.layers.%s.' % i for i in range(24))
        ])

    def forward(self, ids, pos, features, rows, mask, cache):
        x = self.lookup[ids] + self.positions[pos] + features[rows]
        out = []
        for i, layer in enumerate(self.layers):
            x, k, v = layer(x, mask, cache[2 * i], cache[2 * i + 1])
            out.extend([k, v])
        return F.linear(x[-1:], self.head).reshape(-1), torch.stack(out, 0)


if __name__ == '__main__':
    net = Semantic(load_gpt()).eval()
    n = 18
    inputs = (torch.arange(n), torch.arange(n), torch.zeros(10, 512),
              torch.zeros(n, dtype=torch.long), torch.zeros(n, n + 1), torch.zeros(48, 16, 1, 32))
    torch.onnx.export(net,
                      inputs,
                      'semantic.fp.onnx',
                      opset_version=17,
                      input_names=['ids', 'pos', 'features', 'rows', 'mask', 'cache'],
                      output_names=['logits', 'next'],
                      dynamic_axes={
                          'ids': {
                              0: 'n'
                          },
                          'pos': {
                              0: 'n'
                          },
                          'features': {
                              0: 'text'
                          },
                          'rows': {
                              0: 'n'
                          },
                          'mask': {
                              0: 'n',
                              1: 'full'
                          },
                          'cache': {
                              2: 'past'
                          },
                          'next': {
                              2: 'full'
                          }
                      })
    quantize_dynamic('semantic.fp.onnx',
                     'model/semantic.onnx',
                     op_types_to_quantize=['MatMul', 'Gemm'],
                     weight_type=QuantType.QInt8,
                     per_channel=True)
    print('semantic exported')
