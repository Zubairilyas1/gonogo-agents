# DDR-004: Run the embedding model with fastembed instead of sentence-transformers

| | |
|---|---|
| **Status** | Proposed (needs Zubair's agreement: it changes a fixed decision in the work plan, Section 3) |
| **Date** | 2026-12-02 |
| **Task** | S10 (chunk, embed, index), used again by S13 (search queries) |

**Context.** The work plan fixes the embedding model as BAAI/bge-small-en-v1.5 (384
dimensions, CPU) run with sentence-transformers. sentence-transformers needs PyTorch.
`pip install` on Linux pulls the CUDA build of PyTorch (about 2 GB of wheels); even the
CPU-only build is about 200 MB and needs a separate package index. That cost is paid
by every CI run and by the ingestion and kb images, and the model only runs on CPU.

**Options.**
1. sentence-transformers + PyTorch (CUDA build): simplest pin, about 2 GB.
2. sentence-transformers + CPU-only PyTorch: about 200 MB, extra index URL in every
   requirements file and in CI.
3. fastembed: the same model exported to ONNX, run by ONNX Runtime. No PyTorch.

**Decision.** Option 3, fastembed, with the **same model** (BAAI/bge-small-en-v1.5, 384
dimensions). Chunks are embedded with `passage_embed`, search questions with
`query_embed`, as the model card recommends.

**Why.**
- Install about 50 MB in total (onnxruntime, tokenizers, numpy) instead of 200 MB to 2 GB;
  the pinned set contains no PyTorch.
- Same model and dimension, so the `vector(384)` column and the plan's retrieval design
  stay as they are.
- ONNX Runtime is faster than PyTorch for this small model on CPU.

**Cost.**
- A different library from the plan; the PR asks Zubair to agree.
- fastembed's ONNX export can differ from the PyTorch model in the last decimals; the
  retrieval quality gate (S14, 20 hand-written queries) measures the result either way.
- In Kubernetes only the tool layer may reach the internet, so the model is downloaded
  **when the image is built** (CI/Jenkins have internet) and stored in the image, not
  fetched by the pod.

**Checked.** A local run of the real model: 384-number vectors, and two sentences about
losing lecture notes score clearly closer to each other than to an unrelated sentence.

**AI use.** Drafted with Claude Code; options, sizes and the image-build choice checked
and decided by us.
