"""Run QLoRA with MLX-LM on Apple Silicon or a supported Linux MLX build."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "data")
    parser.add_argument("--model", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    parser.add_argument("--iters", type=int, default=80)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--num-layers", type=int, default=8)
    parser.add_argument("--val-batches", type=int, default=8)
    parser.add_argument("--max-seq-length", type=int, default=384)
    parser.add_argument("--adapter-path", required=True, type=Path)
    args = parser.parse_args()

    try:
        import mlx.core as mx
        import mlx_lm
    except (ImportError, OSError) as exc:
        parser.error(f"Could not load MLX-LM in this environment: {exc}")
    if min(args.iters, args.batch_size, args.num_layers, args.val_batches, args.max_seq_length) < 1:
        parser.error("Training parameters must be positive.")
    if args.adapter_path.exists() and (
        not args.adapter_path.is_dir() or any(args.adapter_path.iterdir())
    ):
        parser.error("Use an empty adapter directory for a new run.")

    print(f"MLX-LM {mlx_lm.__version__} on {mx.default_device()}", flush=True)
    command = [
        sys.executable, "-m", "mlx_lm", "lora", "--model", args.model,
        "--data", str(args.data.resolve()), "--train", "--fine-tune-type", "lora",
        "--mask-prompt", "--batch-size", str(args.batch_size),
        "--num-layers", str(args.num_layers), "--val-batches", str(args.val_batches),
        "--max-seq-length", str(args.max_seq_length), "--iters", str(args.iters),
        "--seed", "42", "--steps-per-eval", str(min(20, args.iters)),
        "--steps-per-report", str(min(5, args.iters)),
        "--adapter-path", str(args.adapter_path),
    ]
    return subprocess.call(command)


if __name__ == "__main__":
    raise SystemExit(main())
