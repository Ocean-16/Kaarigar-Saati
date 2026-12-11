
"""Multilingual offline evidence reranking."""

import math

MODEL_NAME = (
    "cross-encoder/"
    "mmarco-mMiniLMv2-L12-H384-v1"
)


class EvidenceReranker:

    def __init__(self, model_name=MODEL_NAME):

        self.model_name = model_name
        self.tokenizer = None
        self.model = None
        self.torch = None

        self.max_length = 512
        self.batch_size = 4

    def load(self):

        if self.model is not None:
            return

        import torch

        from transformers import (
            AutoTokenizer,
            AutoModelForSequenceClassification
        )

        tokenizer = AutoTokenizer.from_pretrained(
            self.model_name,
            local_files_only=True
        )

        model = (
            AutoModelForSequenceClassification
            .from_pretrained(
                self.model_name,
                local_files_only=True,
                use_safetensors=True
            )
        )

        model.to("cpu")
        model.eval()

        if model.config.num_labels != 1:
            raise ValueError(
                "Expected single-score ranking model"
            )

        self.tokenizer = tokenizer
        self.model = model
        self.torch = torch

    def score(self, query, passage):

        if not query.strip() or not passage.strip():
            raise ValueError(
                "Query and passage cannot be empty"
            )

        self.load()

        query_tokens = self.tokenizer.encode(
            query,
            add_special_tokens=False
        )

        if len(query_tokens) > 128:
            raise ValueError(
                "Retrieval query is too long"
            )

        features = self.tokenizer(
            query,
            passage,
            truncation="only_second",
            max_length=self.max_length,
            stride=64,
            return_overflowing_tokens=True,
            padding=True,
            return_tensors="pt"
        )

        features.pop(
            "overflow_to_sample_mapping",
            None
        )

        scores = []

        total_windows = (
            features["input_ids"].shape[0]
        )

        with self.torch.inference_mode():

            for start in range(
                0,
                total_windows,
                self.batch_size
            ):

                batch = {
                    key: value[
                        start:start + self.batch_size
                    ]
                    for key, value in features.items()
                }

                outputs = self.model(**batch)

                scores.extend(
                    outputs.logits
                    .reshape(-1)
                    .tolist()
                )

        if not scores or not all(
            math.isfinite(score)
            for score in scores
        ):
            raise ValueError(
                "Invalid reranking scores"
            )

        return {
            "score": max(scores),
            "windows": total_windows
        }

    def rerank(
        self,
        query,
        candidates,
        top_k=3
    ):

        if not candidates or top_k <= 0:
            return []

        ranked = []

        for original_rank, item in enumerate(
            candidates,
            1
        ):

            result = self.score(
                query,
                item["text"]
            )

            ranked.append({
                **item,
                "original_rank": original_rank,
                "reranker_score": result["score"],
                "evaluated_windows": result["windows"]
            })

        ranked.sort(
            key=lambda item: item["reranker_score"],
            reverse=True
        )

        return ranked[:top_k]


evidence_reranker = EvidenceReranker()
