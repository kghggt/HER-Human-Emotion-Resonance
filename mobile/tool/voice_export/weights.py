from pathlib import Path
import torch, pickle, collections, types


class HParams:

    def __getitem__(self, key):
        return vars(self)[key]

    def keys(self):
        return vars(self).keys()

    def __repr__(self):
        return repr(vars(self))


class SafeUnpickler(pickle.Unpickler):

    def find_class(self, module, name):
        return {
            ('utils', 'HParams'): HParams,
            ('collections', 'OrderedDict'): collections.OrderedDict,
            ('torch._utils', '_rebuild_tensor_v2'): torch._utils._rebuild_tensor_v2,
            ('torch', 'HalfStorage'): torch.HalfStorage,
            ('torch', 'FloatStorage'): torch.FloatStorage,
            ('torch', 'LongStorage'): torch.LongStorage
        }[(module, name)]


def load_vits():
    return torch.load('SoVITS_weights/Her_e8_s880.pth',
                      map_location='cpu',
                      pickle_module=types.SimpleNamespace(__name__='restricted',
                                                          Unpickler=SafeUnpickler))


def load_gpt():
    return {
        k[6:]: v.float()
        for k, v in torch.load('GPT_weights/Her-e15.ckpt', map_location='cpu', weights_only=True)
        ['weight'].items()
    }


if __name__ == '__main__':
    d = load_vits()
    print(d['config']['model'], d['config']['data'])
    print([k for k in d['weight'] if 'quantizer' in k][:12])
