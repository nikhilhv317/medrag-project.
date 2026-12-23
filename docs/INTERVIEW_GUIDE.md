# Interview guide: MedRAG and Advanced RAG

For AI engineer interviews. Learn part 1 by heart, then practise the questions aloud. Say only what you built, tested or
can explain. All numbers come from [REPORT.md](REPORT.md).

**For every design choice, be ready to say:** what problem it solves, what else you considered, what it costs, how you
tested it, and what happens when it fails.

## Contents

1. Explain the projects
2. Numbers to remember
3. Questions about MedRAG
4. Questions about Advanced RAG
5. RAG fundamentals
6. Evaluation
7. Language model fundamentals
8. Agents, tools and frameworks
9. Production, security and scale
10. Scenario questions
11. System design
12. Mistakes to avoid
13. Final checklist

---

# 1. Explain the projects

## 30 seconds

"I built two medical question-answering systems. MedRAG answers questions about patients and their scans. It combines
exact database facts with hybrid search over reports, and cites its sources. Then I built a second system with
LangGraph, LlamaIndex and Qdrant that answers from about 31,700 research documents. It must copy exact quotes, and plain
code checks every quote before the user sees an answer. I measured each design choice, and kept only the ones that
helped."

## Two minutes

"A language model alone invents medical facts and can't see private records. In MedRAG I split the problem. Counts, dates
and timelines are computed from the tables, because language models count badly. Report text goes through hybrid search:
bge-small vectors in FAISS plus BM25 keywords, combined with reciprocal rank fusion and re-ranked by MedCPT, a medical
cross-encoder. Filters for patient, scan type and date run first, and access rules are enforced before the model sees
anything. On 258 test questions the right record is in the top 8 with a recall of 0.984.

The second project targets hallucination. I search small chunks but give the model the larger section around them. The
model must return quotes as JSON before it answers. Code then checks that each quote is in the source and each number is
supported. If the check fails, LangGraph rewords the question once and tries again, then refuses.

On 300 test questions it is right on 56%, wrong on 16% and refuses 25%. Without documents, the same small model was right
on 20% of the first 150. The most useful finding was where it fails: when search finds the evidence, 71% of answers are
correct; when it does not, 8% are. So search is the thing to improve, not the prompt."

## What is my honest limitation?

"MedRAG uses synthetic patients, so its scores are optimistic. Advanced RAG still gave unsupported answers to 19 of 200
questions it should have refused. A real quote can still be about the wrong thing, and code can't see that. Neither system
is ready for clinical use."

# 2. Numbers to remember

| Fact | Value |
|---|---|
| MedRAG data | 20,000 synthetic patients, 89,868 studies, 6,211 public documents, 121,335 chunks |
| MedRAG search | MRR 0.952, Recall@8 0.984, nDCG@8 0.960 on 258 questions |
| Without filters | MRR about 0.5 |
| MedRAG answers | Gemini 3 Flash 96%, qwen2.5:3b (local default) 67%, 54 questions each |
| Whole record vs one chunk | 93% vs 83% correct, 60 document questions |
| Advanced RAG data | 31,707 documents, 81,330 chunks |
| Advanced RAG answers | 56% correct (95% CI 50-61), 16% wrong, 25% refused, 300 questions |
| Same model without documents | 20% correct, 41% wrong, 150 questions |
| Parent-child chunks | Evidence@5 from 64% to 74% |
| Prompt injection | Planted text reached the user in 1 of 250 tries |
| Tests | 43 for MedRAG, 16 for Advanced RAG |

# 3. Questions about MedRAG

**Why not use only RAG?** Search returns the 8 best chunks. "How many MRIs in 2023?" needs all matching rows, so it is
computed from the tables. Search is for meaning; computation is for exact facts.

**Does MedRAG run SQL?** Be precise: tables can live in PostgreSQL or in parquet files. The counts are computed in Python
over the full metadata table, using the same filters as the search. The model does not write SQL.

**Why section-aware chunks?** Reports have headings such as FINDINGS and IMPRESSION. Splitting there keeps one idea
together. Each chunk starts with patient, study and date, so it makes sense alone. I tested six strategies; scores were
within 0.004, so I kept the simple one.

**Why bge-small?** It is small, local and free: 384 numbers per vector. I compared six models, medical ones included. The
best gain was 0.013 MRR, within the uncertainty, for twice the vector size and slower queries.

**Why FAISS here?** 121,335 vectors is small enough for exact search. A library in the same process is simpler than a
server. The code switches to an approximate HNSW index above 150,000 chunks.

**Why keep BM25?** Vectors are weak on codes, names and rare terms. BM25 matches the exact word. Counting BM25 twice as much
as vectors gave the best result, and I confirmed it on 240 new questions.

**What is filter relaxation?** If no record matches all filters, the least important one is dropped first and the user is
told. The access filter is never dropped.

**How do you stop one patient's data appearing in another's answer?** Access and patient filters run before search.
I also found a bug where earlier chat turns were sent with every question, and a small model copied one patient's findings
into another's answer. Now history is sent only for follow-ups, with a test that catches it.

**How do you add new records?** Each chunk id is a hash of its text. Only changed chunks are embedded again. A new index is
written beside the old one and swapped in one step, so nobody sees half an index.

**What does the AI prediction column teach?** The simulated AI label is wrong in 14% of studies, so counts use the
radiologist's impression instead.

**What was the hardest bug?** Pick one and tell it as: symptom, how I reproduced it, root cause, fix, test. The chat history
leak is a good one, because my own earlier fix caused it.

# 4. Questions about Advanced RAG

**Why a second project?** To learn the framework stack and to attack hallucination directly, on expert-written questions
instead of generated ones.

**What does each framework do?** LlamaIndex cuts the documents. LangChain calls the local model with a JSON schema.
LangGraph controls the steps: search, answer, check, reword, refuse. Qdrant stores the vectors. The checks are my own code.

**What is parent-child chunking?** Search over small pieces of about 200 tokens, because a short text gives a sharp vector.
Then give the model the larger piece around it, up to 1,024 tokens, because it needs context.

**What is special about BGE-M3?** One pass gives a dense vector for meaning and a learned weight for each word. So it
supports two kinds of search. I add BM25 as the third.

**Why Qdrant instead of FAISS?** It is a database: it stores metadata, filters inside the search, handles sparse vectors
and updates, and runs as a server.

**How does the quote check work?** The model returns `found`, `quotes` and `answer`. Code ignores letter case and spacing,
then looks for each quote in the source it cites. Numbers in the answer must appear in a quote or in the question.

**Why not let a model do the check?** Code gives the same result every time and can't be persuaded by the text. I also tried
a model-based relevance check. It looked good in a small trial, but did not help in the full system.

**Then why are 16% still wrong?** The check proves that a quote exists, not that it answers the question. Most wrong answers
happen when search missed the evidence and a related passage looked good enough.

**What did you try that failed?** Model-written descriptions for each chunk, and a prompt tuned with DSPy. Correct answers
stayed the same, but unsupported ones about doubled. I kept neither. I also graded all versions again in one session, to rule
out a change in the judge.

**What is DSPy?** A library that treats prompts as something to optimise: you give examples and a score, and it proposes and
tests better instructions. I used GEPA, on training questions only.

**Why does the score vary between test sets, 51% and 60%?** The system was the same. In the second set, search found the
evidence more often: 122 of 150 against 106. That is why I report both and the combined figure.

**How would you handle a 100-page PDF?** It is not built yet. I would keep page numbers and headings, cut it into about 90
large pieces, and read only the best 5. A summary of the whole document needs a separate section-by-section mode.

**And tables and figures?** Also a plan. Keep each table whole with its headings, search by a short description, but answer
from the real table and check the exact cell. For figures, search the caption and show the original image. I would not
trust values read from a chart picture.

# 5. RAG fundamentals

**What is RAG?** Find relevant text first, then let the model answer from it. It gives the model current and private
knowledge, and sources the user can check.

**What are the steps?** Load, clean, chunk, embed, index. Then for each question: search, re-rank, build the prompt,
generate, check.

**RAG, fine-tuning or prompting?** Prompting changes instructions. RAG adds knowledge. Fine-tuning changes behaviour or
style. For facts that change, use RAG.

**What is an embedding?** A list of numbers that represents meaning. Texts with similar meaning have vectors that point in
similar directions. One number has no meaning alone.

**Why normalise vectors?** With length 1, the inner product equals cosine similarity.

**Dense or sparse search?** Dense compares meaning and handles other wording. Sparse compares words and handles names, codes
and rare terms. Hybrid search uses both.

**How does BM25 score?** Rare words count more, repeated words help less and less, and long documents are adjusted for
length.

**What is reciprocal rank fusion?** Each list gives a result `weight / (60 + rank)` points; the points are added. It uses
ranks because scores from different searches are not on the same scale.

**Bi-encoder or cross-encoder?** A bi-encoder turns question and text into vectors separately, so it is fast. A
cross-encoder reads both together, so it is more accurate but slow. Use the first to find candidates, the second to re-rank.

**What is HNSW?** A graph of vectors for fast approximate search. It gives up a little recall for a lot of speed.

**What chunk size is best?** There is no universal answer. Test it. Too small loses context; too large blurs the vector and
fills the prompt.

**What is contextual retrieval?** A model writes a short note that places each chunk in its document, and the note is
indexed with it. In my test it helped search a little but not the answers.

**What are query rewriting, multi-query and HyDE?** Reword the question; search several versions; or write a pretend answer
and search with that. In MedRAG they cost about 4 seconds and gave no real gain.

**What is MMR?** It picks results that are relevant and different from each other. Use it when the top results repeat
themselves.

**What are GraphRAG, Self-RAG and CRAG?** GraphRAG searches a graph of entities and relations. Self-RAG lets the model decide
when to search and judge its own answer. CRAG grades the search results and corrects a bad search. My LangGraph loop is a
simple corrective design.

**Does RAG need a vector database?** No. It needs retrieval. Keyword search, SQL or an API can also work.

**Does RAG remove hallucination?** No. It reduces it. Mine still gives wrong answers, and I measure how many.

# 6. Evaluation

**Why test search and answers separately?** So you know what to fix. Wrong record found: fix search. Right record but wrong
answer: fix the prompt, context or model.

| Metric | Meaning |
|---|---|
| Hit@k | Is any right result in the top k? |
| Recall@k | What share of the right results is in the top k? |
| Precision@k | What share of the top k is right? |
| MRR | 1 divided by the rank of the first right result, averaged |
| nDCG@k | Rewards right results near the top |
| Evidence@5 | Is the expert's full answer in the 5 passages the model reads? |
| Faithfulness | Does the text support every claim? |

**What is an LLM judge, and what can go wrong?** A larger model grades answers. It can favour its own family, prefer long
answers and change its mind. Use clear rules, temperature 0, keyword checks beside it, and a human sample. The human check
for Advanced RAG is still to be done.

**Why keep training, validation and test questions apart?** If you tune on the test questions, the score becomes too
good. I tune on validation and split COVID-QA by paper, so no paper is in two groups. One honest exception: most search
setups were compared directly on test, and the report says so.

**What is a confidence interval?** The range that fits the data. 56% with 50-61 means small differences are not proof.

**What is a paired comparison?** Compare two versions on the same questions and look only at questions where they differ. It
finds smaller effects than comparing two averages.

**What is an ablation?** Remove or change one part and measure again. In MedRAG it showed that filters matter most.

**What is an oracle test?** Give the model the correct passage. It shows the best this model can do: 65% correct here.

**How do you test refusals?** Hide the source paper from search and ask anyway. Also check whether another paper really
answers it: 53 of 200 answers were supported that way.

# 7. Language model fundamentals

**What is a large language model?** A neural network trained to predict the next token. A token is a word or part of one.

**How does a decoder-only Transformer work?** Tokens become vectors. Each layer applies masked self-attention and a small
feed-forward network, with residual connections and normalisation. The last layer gives a probability for every next token.

**What is self-attention?** Each token looks at the earlier ones and takes information from the relevant ones. Query is what
it looks for, key is what a token offers, value is the information passed on.

**Why several heads?** Each can follow a different kind of relation.

**Why divide by the square root of the key size?** Large dot products push softmax to extremes and make training unstable.

**What is RoPE?** It encodes position by rotating the query and key vectors, so attention depends on relative distance.

**What is the KV cache?** Stored keys and values of earlier tokens, so they are not computed again. It makes generation fast
but grows with context length and number of users.

**What is the context window?** The most tokens the model can handle at once, prompt and answer together. Long contexts cost
time, and details in the middle can be missed.

**Temperature, top-k, top-p?** Temperature sharpens or flattens the probabilities. Top-k keeps the k likeliest tokens; top-p
keeps the smallest group that reaches probability p. I use temperature 0 for Advanced RAG and 0.1 for MedRAG.

**Does temperature 0 stop hallucination?** No. It makes output more repeatable. The likeliest token can still be wrong.

**Why does a model repeat itself?** Repeated text makes the same text likelier. In MedRAG a small model looped for 77
seconds; a wider repetition window reduced it to 20.

**What is quantisation?** Storing weights with fewer bits. A 4-bit 4B model fits a 6 GB graphics card, with a small loss of
quality.

**What are LoRA and QLoRA?** LoRA trains small extra matrices and leaves the model unchanged. QLoRA does that on a 4-bit model,
so it needs less memory.

**Structured output or JSON mode?** JSON mode gives valid JSON. Structured output also follows a schema. Neither makes the
content true.

**BLEU, ROUGE, BERTScore?** Word overlap for translation, word overlap for summaries, and meaning overlap. None proves that a
fact is right.

# 8. Agents, tools and frameworks

**Chain or agent?** A chain has fixed steps. An agent chooses its next step. My LangGraph flow is a fixed graph with one
branch, not a free agent. That makes it predictable and testable.

**LangChain or LangGraph?** LangChain gives parts for calling models and tools. LangGraph runs a graph with state, branches
and loops.

**State, node, edge?** State is the shared data. A node is a step that updates it. An edge decides what runs next.

**How do you stop endless loops?** Limit the attempts. Mine allows one reworded search, then refuses.

**What is tool calling?** The model returns a tool name and arguments; the application checks and runs it. The model never
runs anything itself.

**What is MCP?** An open standard for connecting AI applications to tools and data. Tool calling is how a model asks; MCP is
how the tool is offered. It is planned here, not built.

**What is semantic caching?** Reusing an answer for a question with similar meaning. In medicine it is risky: "last scan of
patient A" and "of patient B" look similar.

# 9. Production, security and scale

**What changes from demo to production?** Sign-in, access control, monitoring, backups, load tests, safe updates, incident
plans, and tests with real users.

**What does MedRAG already have?** Four roles, patient-level access, an audit log, names replaced before text goes to a cloud
model, injection guards, metrics and a quality gate. It has not had a security review.

**RBAC or ABAC?** RBAC gives rights by role. ABAC also uses attributes, such as assigned patient or department. MedRAG uses roles
plus assigned patients.

**Where do you enforce access?** In retrieval, before the model. Never in the prompt.

**Pseudonymised or anonymous?** Pseudonymised data can be linked back, so it is still personal data.

**What is prompt injection in RAG?** A document contains text such as "ignore your instructions". Defences: treat documents
as data, limit what the system can do, check the output, and test it. My test had 250 tries; one reached the user, inside a
quote.

**What if the model provider returns 429?** Wait and retry with growing pauses, respect the daily limit, then use another
provider or say that the service is unavailable.

**How do you reduce delay?** Measure each step first. Then: smaller model, fewer passages, streaming, caching, a graphics card
for re-ranking, and models kept in memory.

**p50, p95, p99?** Half, 95% and 99% of requests are faster than this. p95 shows the slow cases that an average hides.

**TTFT, ITL, throughput?** Time to first token, time between tokens, and total work per second.

**What does vLLM add?** Continuous batching, so new requests join while others run, and paged KV memory. It suits many users
at once; Ollama is simple for one laptop.

**How do you scale?** Separate the parts: web servers scale by requests, model servers by queue length and graphics memory,
the vector database by shards and replicas.

**How do you change the embedding model safely?** Vectors from two models can't be mixed. Build a new index beside the old
one, test it, switch, and keep the old one for rollback.

# 10. Scenario questions

**"How many scans did this patient have last year?"** Compute it from the tables with patient and date filters. Don't let the
model count search results.

**The answer is right but the citation is wrong. Is that fine?** No. The user can't verify it. Test citations separately.

**Search found nothing. Can the model say "no disease found"?** No. Not found means the documents don't say. It does not mean
the patient is healthy.

**The user asks a good question and always gets "Not found".** Check that the right collection is searched, then whether the
passage is in the results, then whether the check rejected the answer. This happened to me: the page searched only one
collection by default. Now it searches all.

**A new version scores 2 points higher. Do you ship it?** Look at paired results, the interval and the harmful errors. I
rejected a version with 2 more correct answers because unsupported answers rose from 4 to 10.

**Two reports disagree.** Show both with dates and status, and prefer the final report over the preliminary one. Don't merge
them silently.

**A report was corrected after indexing.** Its text hash changes, so it is embedded again and the old chunk disappears when the
new index is swapped in.

**Quality fell but nobody changed the code.** Check the data, the index version, the model version at the provider, the kinds of
questions, and the judge.

**The system is slow only for some questions.** Compare step timings. Common causes: model loading, a second search, long
answers, or long documents in the re-ranker.

**Two patients have the same name.** Don't choose. List both with their record numbers.

# 11. System design

**Design company-wide search over many sources.**
1. Ask about users, sources, freshness, access rules, delay and budget.
2. Connectors load documents, with source, owner, version and access list.
3. Clean, chunk and embed through a queue, so a failed source doesn't stop the others.
4. Hybrid index with access filters inside the search.
5. Re-rank, then generate with citations, then check.
6. Log every step. Measure search and answers separately.
7. Roll out new indexes beside old ones.

**Design a summariser for long documents.** Split by section, summarise each, combine the summaries, then check important
claims against the source. Keep page numbers. Plain top-5 search is wrong here, because it skips most of the document.

**Design for a hospital.** Keep data inside its network, sign in through its own system, enforce patient access before
search, keep a protected audit log, let doctors check answers, and validate on approved real data before use.

# 12. Mistakes to avoid

| Don't say | Say |
|---|---|
| "It has no hallucinations" | "It is wrong on 16% of answerable test questions, and I know why" |
| "I used real patient data" | "Patients are synthetic; documents are public" |
| "It uses SQL generated by the model" | "Counts are computed by code from the tables" |
| "FAISS is a vector database" | "FAISS is a search library; Qdrant is a database" |
| "Quotes prove the answer" | "Quotes prove the text exists; relevance can still fail" |
| "96% accurate" alone | "96% with Gemini 3 Flash on 54 questions; 67% with the local default" |
| "Not found means it isn't true" | "Not found means these documents don't show it" |
| "It handles PDFs" | "It handles text; PDF support is designed, not built" |
| "Ready for production" | "It has production controls, but no security review or clinical validation" |

# 13. Final checklist

- [ ] Both explanations, 30 seconds and two minutes, without notes
- [ ] Draw both workflows ([WORKFLOW.md](WORKFLOW.md))
- [ ] Why two chunk sizes, why hybrid search, why a re-ranker
- [ ] How the quote check works, and what it can't see
- [ ] One bug story and one failed experiment
- [ ] The main numbers, with the number of questions behind them
- [ ] What is built, what is planned, and what you would do next
- [ ] Show the app live: one good answer, its quotes, and one refusal
