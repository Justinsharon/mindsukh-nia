"""One-time: build the Vertex AI RAG Engine corpus from server/kb (M02, M03, M04, M07) with Gemini Embedding 2.
Run from Cloud Shell or a laptop:   pip install --user "google-cloud-aiplatform>=1.90" && python3 scripts/build_rag.py PROJECT_ID
Prints the RAG_CORPUS line to add to server/.env (deploy.sh passes it to Cloud Run).
Regions: asia-south1 (Mumbai) keeps data in India. us-central1 / us-east1 / us-east4 / europe-west1 are allowlist-only
for new projects, so they are not used. If Mumbai refuses, the script retries in europe-west3."""
import pathlib, sys, time

if len(sys.argv) < 2:
    sys.exit("usage: python3 scripts/build_rag.py PROJECT_ID [REGION]")
PROJECT = sys.argv[1]
REGIONS = [sys.argv[2]] if len(sys.argv) > 2 else ["asia-south1", "europe-west3"]
EMBEDDERS = ["gemini-embedding-2", "gemini-embedding-2-preview", "text-embedding-005"]
KB = pathlib.Path(__file__).resolve().parent.parent / "server" / "kb"
FILES = [p for p in sorted(KB.glob("*.md")) if p.name[:3] in ("M02", "M03", "M04", "M07")]

import vertexai  # noqa: E402
from vertexai import rag  # noqa: E402

for region in REGIONS:
    vertexai.init(project=PROJECT, location=region)
    for model in EMBEDDERS:
        try:
            corpus = rag.create_corpus(
                display_name="mindsukh-nia-kb",
                description="MindSukh KB v2: approved guidance, crisis protocol, care paths, content library",
                backend_config=rag.RagVectorDbConfig(rag_embedding_model_config=rag.RagEmbeddingModelConfig(
                    vertex_prediction_endpoint=rag.VertexPredictionEndpoint(
                        publisher_model=f"publishers/google/models/{model}"))))
        except Exception as e:  # noqa: BLE001
            print(f"  {region} / {model}: {str(e)[:140]}")
            continue
        print(f"Corpus created in {region} with {model}: {corpus.name}")
        for f in FILES:
            rag.upload_file(corpus_name=corpus.name, path=str(f), display_name=f.name,
                            transformation_config=rag.TransformationConfig(
                                chunking_config=rag.ChunkingConfig(chunk_size=512, chunk_overlap=80)))
            print("  uploaded", f.name)
        time.sleep(5)
        r = rag.retrieval_query(rag_resources=[rag.RagResource(rag_corpus=corpus.name)],
                                text="what to say if someone mentions self-harm",
                                rag_retrieval_config=rag.RagRetrievalConfig(top_k=2))
        print("Test retrieval:", [c.source_display_name for c in r.contexts.contexts])
        print(f"\nAdd to server/.env:\nRAG_CORPUS={corpus.name}\nRAG_LOCATION={region}")
        sys.exit(0)
sys.exit("Could not create a corpus. Check that the Vertex AI API is enabled and try: python3 scripts/build_rag.py PROJECT europe-west4")
