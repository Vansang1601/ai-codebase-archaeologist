"""Runtime gate for the supplied Kaggle stack. This file never installs packages."""
from importlib.metadata import version
import inspect
import json


def main():
    import bitsandbytes as bnb
    import torch
    from peft import prepare_model_for_kbit_training
    from transformers import Trainer, TrainingArguments

    versions = {name: version(name) for name in
                ("torch", "transformers", "datasets", "accelerate", "peft", "bitsandbytes")}
    print(json.dumps({**versions, "cuda": torch.version.cuda}, indent=2))
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise SystemExit("Expose exactly one supported CUDA device.")
    if "gradient_checkpointing" not in inspect.signature(TrainingArguments).parameters:
        raise SystemExit("Unexpected TrainingArguments interface.")
    if "resume_from_checkpoint" not in inspect.signature(Trainer.train).parameters:
        raise SystemExit("Trainer does not expose the expected resume interface.")
    if "use_gradient_checkpointing" not in inspect.signature(prepare_model_for_kbit_training).parameters:
        raise SystemExit("Unexpected PEFT gradient-checkpointing interface.")
    layer = bnb.nn.Linear4bit(64, 32, bias=False, compute_dtype=torch.float16,
                              quant_type="nf4", compress_statistics=True).to("cuda")
    sample = torch.ones((2, 64), dtype=torch.float16, device="cuda", requires_grad=True)
    out = layer(sample)
    out.float().mean().backward()
    torch.cuda.synchronize()
    if (layer.weight.quant_state is None or sample.grad is None
            or not torch.isfinite(out).all().item() or not torch.isfinite(sample.grad).all().item()):
        raise SystemExit("NF4 CUDA forward/backward verification failed.")
    print("NF4 CUDA forward/backward passed", torch.cuda.get_device_name(0),
          torch.cuda.get_device_capability(0), torch.cuda.max_memory_allocated() // (1024 ** 2), "MiB")


if __name__ == "__main__":
    main()
