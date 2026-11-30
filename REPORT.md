# IT Insight AI – Submission Report

**1. Approach.** A Clean-Architecture modular monolith ingests official annual-report PDFs page by page, chunks them without crossing pages, and indexes them for retrieval. A dashboard compares validated metrics across TCS, Infosys and HCLTech; a RAG assistant answers questions only from selected reports, with page-level citations or the exact “Not found in the provided annual reports.”

**2. Tools, models, libraries.** Python, Streamlit, Plotly, PyMuPDF, Pandas, Sentence Transformers (all-MiniLM-L6-v2), FAISS, Google Gemini via google-genai, python-dotenv, pytest.

**3. Constraints.** One-day hackathon; machine-readable PDFs only; free-tier Gemini quotas; annual-report formats differ between companies; local CPU-only inference.

**4. Assumptions.** Indian April–March fiscal years (“FY25”/“fiscal 2025” = FY2024-25). Consolidated figures preferred. Geography/vertical metrics compared as disclosed revenue shares. Segment names are company-specific.

**5. Top five design decisions.**
1. Answers are rebuilt from validated claims only; unverifiable LLM statements are dropped.
2. One deterministic validator for every metric: the quoted text must be on the cited page and contain the value.
3. No INR↔USD conversion; basis/unit mismatches are disclosed.
4. Gemini, embeddings and FAISS sit behind interfaces wired in one composition root.
5. Visible fallbacks (extractive answers, keyword embeddings) instead of silent substitution.

**6. AI-assistant support.** Claude (Anthropic) generated the initial architecture, code skeleton, services, tests and documentation; the team reviewed, ran and adapted it. _(Team: add any further AI use.)_

**7. Prior work referred to.** Official documentation of the libraries listed above. _(Team: add any other references actually used.)_

**8. Failed attempts.** Sandbox could not download reports or model weights, so verification used synthetic PDFs. Early fallback answers split sentences at line wraps and absorbed footer page numbers; generic terms outranked specific ones until IDF weighting was added; rejected metric candidates could overwrite validated records until they received separate IDs.
