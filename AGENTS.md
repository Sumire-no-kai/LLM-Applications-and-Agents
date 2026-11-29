# Repository guidance

- This repository is a personal technical notebook for learning to build LLM applications and agents, in two topics: the agent harness and retrieval-augmented generation (RAG). Write study notes primarily in Chinese and preserve the author's voice. The README may be bilingual.
- Put each note in its own numbered folder inside its topic directory, for example `Harness/01-agent-loop/`: the note is that folder's `README.md`, and the note's code and sample data sit beside it. List the note in the topic directory's README. A note may start from one question or explore one concept; do not impose a fixed template.
- The harness project, Wippen, lives in its own repository (`../Wippen`, github.com/Sumire-no-kai/Wippen) with its plan in `docs/plan.md`. This repository holds only the notes and each note's own experiments; link to Wippen at a tag such as `harness-note-02`.
- All code shares one virtual environment at the repository root (`.venv`, from `requirements.txt`). Scripts load the API key from the git-ignored root `.env` themselves (see `.env.example`), so they also run from an IDE. Never commit `.env` or print its contents.
- `ROADMAP.md` is the study roadmap for both topics; keep it accurate as notes cover its knowledge points. Its study order and common questions link to knowledge-point headings by anchor, so update those links when a heading changes.
- Distinguish verified results (code that ran, measurements, documentation checked on a stated date) from hypotheses or open questions. Do not invent outcomes, numbers or product behaviour.
- Products, specifications and defaults change quickly. Cite a primary source for claims about them, and say when it was checked.
- Follow the existing organization and formatting when editing notes, and check any new or changed relative links.
- Keep public-facing descriptions focused on the study notes and what readers will find here.
