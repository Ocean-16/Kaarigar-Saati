
import torch

from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification
)


MODEL_NAME = (
    "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli"
)


class NLIVerifier:

    def __init__(self):

        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL_NAME,
            local_files_only=True
        )

        self.model = (
            AutoModelForSequenceClassification
            .from_pretrained(
                MODEL_NAME,
                local_files_only=True,
                use_safetensors=True
            )
        )

        labels = {str(v).lower() for v in self.model.config.id2label.values()}
        if labels != {"entailment", "neutral", "contradiction"}:
            raise ValueError("Unexpected NLI label mapping")
        self.model.to("cpu")
        self.model.eval()

    def verify(self, evidence, claim):

        if not evidence.strip() or not claim.strip():
            raise ValueError("Evidence and claim required")

        inputs = self.tokenizer(
            evidence,
            claim,
            return_tensors="pt",
            truncation=False
        )

        if inputs["input_ids"].shape[1] > 512:
            raise ValueError("Evidence exceeds token limit")

        with torch.inference_mode():

            output = self.model(**inputs)

            probabilities = torch.softmax(
                output.logits, dim=-1
            )[0]

        scores = {
            self.model.config.id2label[index].lower():
                float(probability)
            for index, probability
            in enumerate(probabilities)
        }

        verdict = max(scores, key=scores.get)

        return {
            "verdict": verdict,
            "confidence": scores[verdict],
            "scores": scores
        }
