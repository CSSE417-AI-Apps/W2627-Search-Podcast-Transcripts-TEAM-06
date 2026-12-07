# Podcast Transcript Search

A website for finding podcast episodes by semantic search of their transcripts. The final version will be deployed with Firebase Hosting.

The project is built in phases. Work only on the phase you are asked about, and don't add later-phase tools early.

## Phase 0: Command line search (`phase_0_command_line_search/`)

A pipeline with one Python script per step, named `s<number>_<step>.py` (e.g. `s1_discover.py`):

1. Discover: uses `data/podcasts.json` (details to come)
2. Download
3. Transcribe
4. Chunk
5. Index into a ChromaDB vector database
6. Search

## Phase 1: Local Flask app (`phase_1_local_flask_app/`)

A local web app for search. It uses the ChromaDB database that Phase 0 created, but its code is independent: do not import from the Phase 0 folder.

## Phase 2: Deployed app (`app/`)

The same web app, deployed with GCP tools. This is where the project moves from ChromaDB to the Firestore/Vertex vector database.

## Phase 3: Automatic updates

Improves the Phase 2 app so it can update as new episodes come out.
