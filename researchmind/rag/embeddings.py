class LocalEmbedder:

    def __init__(self, model_path):

        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            model_path,
            device="cpu",
            local_files_only=True,
            trust_remote_code=False
        )

    def encode(self, texts):

        return self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False
        )
