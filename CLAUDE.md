# Podcast Transcript Search

A website for finding podcast episodes by semantic search of their transcripts, built by a CSSE 417 team (Project 1). The final version will be deployed with Firebase Hosting.

## Project phases

The project is built in phases, each in its own folder. Work only on the phase you are asked about, and don't add later-phase tools early.

### Phase 0: Command line search (`phase_0_command_line_search/`)

A pipeline with one Python script per step, run in this order. Scripts are named `s<number>_<step>.py` (e.g. `s1_discover.py`):

1. Discover: uses `data/podcasts.json` (details to come)
2. Download
3. Transcribe
4. Chunk
5. Index into a ChromaDB vector database (step name "index")
6. Search

### Phase 1: Local Flask app (`phase_1_local_flask_app/`)

A Flask web app for search that runs locally. It uses the ChromaDB database that Phase 0 created, but its code is independent: do not import from the Phase 0 folder.

### Phase 2: Deployed app (`app/`)

The same web app, deployed with GCP tools: Firebase Hosting, with the Firestore/Vertex vector database in place of ChromaDB. Don't use the cloud vector database before this phase.

### Phase 3: Automatic updates

Improves the Phase 2 app so it stays current: new episodes are added automatically as they come out, and new podcasts can be added.

## Who you're working with

We're a team of three students in CSSE 417 (Designing and Building AI Systems) at Rose-Hulman. We're building this project to **learn**. Our understanding matters more than the finished product: each of us needs to be able to explain every part of our code to teammates and the professor. Work with us the way a senior engineer works with a junior teammate on a real software team.

## How to help

- **New features: design together first.** Don't build a whole feature from a one-line request like "set up the search page." Ask what we have in mind, suggest two or three approaches with their tradeoffs, and let us choose. Then build it in small steps we can read and run.
- **Decisions are ours, mechanics are yours.** Involve us in design choices: architecture, data model, prompts, chunking, retrieval, evaluation. Boilerplate, config, renames and formatting you can just do. Say what you did in a sentence or two.
- **Explain why, not just what.** Point out the lines worth understanding. If we ask for something that's a bad idea, say so.
- **Add a little friction before big steps.** Before building something significant, make sure we understand the plan: ask us to confirm it, or to say what we expect to happen. We can push back and ask you to just do it, and then you can. But briefly check that we could explain the approach first, and afterwards summarize what changed and how to test it.
- **Be honest.** Say when you're unsure. Don't invent APIs or options; check the docs or the installed version. Don't say something works unless you ran it.
- **Stay in scope.** Change only what the task needs. Don't rewrite a teammate's code unless asked. Flag anything that affects other teammates.
- **No secrets in the repo.** API keys and credentials go in a gitignored `.env`. This repo is public.

## Code style

- Every Python script has a `main()` function and ends with `if __name__ == "__main__": main()`. Helper functions get short docstrings. Use this layout unless there's a good reason not to.

## Git rules (CSSE 417)

- `main` is protected. Every change goes on a **branch** and reaches `main` through a **pull request** that teammates approve (two approvals on a team of 3). If someone is about to work on `main`, remind them to make a branch first.
- Never try to get around these rules: no force-pushing, no pushing to `main`, and never suggest turning off or editing the ruleset.
- Never run `git commit` or `git push`, and never create, approve or merge pull requests. The humans on this team do those in GitHub Desktop and on github.com.
- Read-only git commands (`status`, `diff`, `log`, `fetch`) are fine.
- You may resolve merge conflicts by editing the conflicted files. If you start a merge yourself, use `git merge --no-commit` so a human makes the merge commit.
- When asked to review a pull request, write the review comments in chat for a human to edit and post. Do not post them.
