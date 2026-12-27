import torch, torch.nn as nn, torch.nn.functional as F, torchaudio
from module.models_onnx import SynthesizerTrn
from weights import load_vits
from transformers import HubertConfig, HubertModel
from pathlib import Path

torch.set_grad_enabled(False)


def prepare():
    d = load_vits()
    v = SynthesizerTrn(1025, 32, n_speakers=300, **d['config']['model']).eval()
    del v.enc_q
    result = v.load_state_dict(d['weight'], strict=False)
    print('vits weights', result)
    assert len(result.missing_keys) == 0
    wave, sr = torchaudio.load('flag.wav')
    assert sr == 32000
    feat = torch.stft(F.pad(wave, (704, 704), mode='reflect'),
                      2048,
                      640,
                      2048,
                      torch.hann_window(2048),
                      center=False,
                      return_complex=True)
    spec = (feat.abs().square() + 1e-6).sqrt()
    ge = v.ref_enc(spec, torch.ones_like(spec[:, :1, :]))
    h = HubertModel(HubertConfig.from_pretrained('chinese-hubert-base')).eval()
    state = torch.load('chinese-hubert-base/pytorch_model.bin',
                       map_location='cpu',
                       weights_only=True)
    print(list(state)[:4])
    state = {k.removeprefix('hubert.'): val for k, val in state.items()}
    if 'encoder.pos_conv_embed.conv.weight_g' in state and 'encoder.pos_conv_embed.conv.parametrizations.weight.original0' in h.state_dict(
    ):
        for i, key in enumerate(['weight_g', 'weight_v']):
            state['encoder.pos_conv_embed.conv.parametrizations.weight.original' +
                  str(i)] = state.pop('encoder.pos_conv_embed.conv.' + key)
    res = h.load_state_dict(state, strict=False)
    print('hubert', str(res)[:250])
    assert len(res.missing_keys) == 0
    raw = F.pad(torchaudio.functional.resample(wave, sr, 16000), (0, 9600))
    ssl = h(raw).last_hidden_state.transpose(1, 2)
    prompt = v.extract_latent(ssl).reshape(-1).long()
    print('prompt', prompt.shape, ge.shape)
    prompt.numpy().astype('<i4').tofile('model/prompt.bin')
    return v, ge, prompt


class Decoder(nn.Module):

    def __init__(self, v, ge):
        super().__init__()
        self.enc = v.enc_p
        self.flow = v.flow
        self.dec = v.dec
        self.register_buffer('ge', ge)
        self.register_buffer('embed', v.quantizer.vq.layers[0]._codebook.embed)

    def forward(self, units, phones):
        quantized = F.embedding(units, self.embed).transpose(1, 2)
        quantized = F.interpolate(quantized, scale_factor=2., mode='nearest')
        _, m, logs, mask = self.enc(quantized, phones, self.ge)
        z = self.flow(m + torch.randn_like(m) * torch.exp(logs) * 0.5,
                      mask,
                      g=self.ge,
                      reverse=True)
        return self.dec(z * mask, g=self.ge).reshape(-1)


if __name__ == '__main__':
    v, ge, prompt = prepare()
    net = Decoder(v, ge).eval()
    print('embedding', net.embed.shape)
    phones = torch.randint(5, 200, (1, 22))
    x = prompt[None, :]
    pcm = net(x, phones)
    print(pcm.shape, pcm.abs().max())
    torch.onnx.export(net, (x, phones),
                      'model/vocoder.onnx',
                      opset_version=17,
                      input_names=['units', 'phones'],
                      output_names=['pcm'],
                      dynamic_axes={
                          'units': {
                              1: 'frames'
                          },
                          'phones': {
                              1: 'length'
                          },
                          'pcm': {
                              0: 'samples'
                          }
                      })
    import onnxruntime as ort
    s = ort.InferenceSession('model/vocoder.onnx', providers=['CPUExecutionProvider'])
    for n in [15, 55, 97]:
        out = s.run(None, {'units': x[:, :n].numpy(), 'phones': phones[:, :n // 6 + 3].numpy()})[0]
        print('pcm', out.shape, out.min(), out.max())
