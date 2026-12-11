# Pyannote segmentation model

The optional ONNX overlap model is downloaded from
[ONNX Community](https://huggingface.co/onnx-community/pyannote-segmentation-3.0)
at revision `733a93b6473d019a773298e08cefa686894b1854`.
Its model card declares the MIT license and credits
[pyannote/segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0).
The downloader retains the model card and class mapping alongside local weights.
No model weights are included in this repository.

The inference adapter in this package was written for this project. Its
window-local speaker slots must never be interpreted as named people or stable
speaker identifiers across windows. Pretrained overlap labels are not evaluated
identity/authenticity decisions for Kaarigar Saathi.
