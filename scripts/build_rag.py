"""One-time: build the Vertex AI RAG Engine corpus from server/kb (M02, M03, M04, M07).
Run in Cloud Shell:  pip install --user "google-cloud-aiplatform>=1.90" && python3 scripts/build_rag.py PROJECT_ID
Options:  --region asia-south1   (default; europe-west3 is tried next if Mumbai keeps failing)
          --corpus projects/.../ragCorpora/123   (reuse a corpus that already exists, e.g. after a failed upload)
Prints the RAG_CORPUS line to add to server/.env (then run scripts/deploy.sh).
Embeddings: Gemini Embedding 2 is tried first; RAG Engine currently refuses it ("not allowed for use in Vertex RAG yet"),
so the corpus falls back to text-embedding-005. Each file is retried, and uploaded as .txt if the .md upload fails."""
import pathlib, shutil, sys, tempfile, time

args = sys.argv[1:]
if not args or args[0].startswith("--"):
    sys.exit("usage: python3 scripts/build_rag.py PROJECT_ID [--region R] [--corpus NAME]")
PROJECT = args[0]
opt = lambda k: args[args.index(k) + 1] if k in args else None  # noqa: E731
REUSE = opt("--corpus")
REGIONS = [opt("--region")] if opt("--region") else ["asia-south1", "europe-west3"]
if REUSE:
    REGIONS = [REUSE.split("/locations/")[1].split("/")[0]]
EMBEDDERS = ["gemini-embedding-2", "gemini-embedding-2-preview", "text-embedding-005"]
KB = pathlib.Path(__file__).resolve().parent.parent / "server" / "kb"
FILES = [p for p in sorted(KB.glob("*.md")) if p.name[:3] in ("M02", "M03", "M04", "M07")]

import warnings; warnings.filterwarnings("ignore")  # noqa: E402,E702
import vertexai  # noqa: E402
from vertexai import rag  # noqa: E402


def make_corpus():
    for model in EMBEDDERS:
        try:
            c = rag.create_corpus(
                display_name="mindsukh-nia-kb",
                description="MindSukh KB v2: approved guidance, crisis protocol, care paths, content library",
                backend_config=rag.RagVectorDbConfig(rag_embedding_model_config=rag.RagEmbeddingModelConfig(
                    vertex_prediction_endpoint=rag.VertexPredictionEndpoint(publisher_model=f"publishers/google/models/{model}"))))
            print(f"  corpus created with {model}: {c.name}")
            return c.name
        except Exception as e:  # noqa: BLE001
            print(f"  {model}: {str(e).splitlines()[0][:110]}")
    return None


def upload(corpus: str, f: pathlib.Path) -> bool:
    tmp = pathlib.Path(tempfile.mkdtemp()) / (f.stem + ".txt")
    shutil.copy(f, tmp)
    for attempt, path in enumerate([f, f, tmp, tmp]):
        try:
            rag.upload_file(corpus_name=corpus, path=str(path), display_name=f.name,
                            transformation_config=rag.TransformationConfig(
                                chunking_config=rag.ChunkingConfig(chunk_size=512, chunk_overlap=80)))
            print(f"  uploaded {f.name}" + (" (as .txt)" if path == tmp else ""))
            return True
        except Exception as e:  # noqa: BLE001
            print(f"  {f.name} try {attempt + 1}: {str(e)[:110]}")
            time.sleep(10 * (attempt + 1))
    return False


for region in REGIONS:
    print(f"== {region}")
    vertexai.init(project=PROJECT, location=region)
    corpus = REUSE or make_corpus()
    if not corpus:
        continue
    have = {getattr(x, "display_name", "") for x in rag.list_files(corpus_name=corpus)}
    ok = [f.name in have or upload(corpus, f) for f in FILES]
    if not any(ok):
        print(f"  no files indexed in {region}; trying the next region")
        REUSE = None
        continue
    time.sleep(5)
    try:
        r = rag.retrieval_query(rag_resources=[rag.RagResource(rag_corpus=corpus)], text="what to say if someone mentions self-harm",
                                rag_retrieval_config=rag.RagRetrievalConfig(top_k=2))
        print("  test retrieval:", [c.source_display_name for c in r.contexts.contexts])
    except Exception as e:  # noqa: BLE001
        print("  test retrieval failed (indexing may still be finishing):", str(e)[:120])
    print(f"\n{sum(ok)}/{len(FILES)} files indexed. Add to server/.env, then run scripts/deploy.sh:\nRAG_CORPUS={corpus}\nRAG_LOCATION={region}")
    sys.exit(0)
sys.exit("Could not index the knowledge base. Nia keeps using the built-in keyword search, so the app works without it.")
