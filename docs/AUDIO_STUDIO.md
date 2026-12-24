# Studio audio IA

Open **Studio audio IA** in the admin menu at `/admin/studio-audio`. Older links to the listening tab under **Médias & Audio** retain the selected transcript. The media page still manages uploaded files.

## Authoring

- Edit the full script under **Transcript brut** or use the pencil on a line. Both views share the same words. Click between words or choose **Ajouter un tag** to insert a cue. Search the six groups of English vocal tags, then press Enter to insert a cue. The arrows change its position. A new tag at an occupied boundary replaces the existing cue. Use punctuation for ordinary pacing, ellipses for hesitation and single-word capitals for emphasis. Reserve pause tags for dramatic beats. Use **Scinder au curseur** at a change of mood and give each line a short, sustained delivery. Spoken fillers appear in the spoken transcript. Performance cues such as pauses stay out of the text.
- Choose a named voice or create one from a description. A base voice is optional. Use a different base for each speaker when you need contrasting voices. Listen before accepting a replacement. The six **Sélection TEF** recordings are bundled. Testing an actual line requests speech from Gemini.
- Set the scene under **Général**. Set the speaker’s own background, delivery and recording effect under **Intervenant**. For a mix-only change the worker reuses existing clean takes.
- Use **Enregistrer** to save edits without producing audio. The default generation action reuses unchanged speech. Use **Générer** or **Régénérer** on a line for a single take, including on an older recording. The first full render of an older recording requires confirmation. Recreating speech can change the performance.
- Press play directly on a voice or a line to audition it. During script playback the studio follows the current line and word. New mixes use measured take lengths and estimate word onsets from speech activity. Older recordings without timing data use text-length estimates.
- Compare **Aperçu** with **Audio actuel**. The editor header shows the preview’s version and generation date whenever an aperçu exists. Check the spoken transcript and listen for clipped syllables, distracting sounds, mispronounced names and ambiguous speakers. **Approuver** replaces the transcript and recording for eligible draft questions together. Published snapshots remain unchanged.

## Operations

Apply Alembic revision `0071_audio_studio` with the migration connection before serving the new route. Run the API and Celery worker from the same release with the frozen API dependencies. They need access to the same PostgreSQL database and private storage. Gemini requests require the existing server-side Gemini credentials. Keep the previous approved media while any saved question version references it.

From `apps/api`, run `uv run python -m app.cli.studio_library` to refresh the catalogue metadata. Review the diff, including IDs in use, before shipping a refreshed catalogue. The optional `--samples featured` and `--samples all` flags render missing samples and consume provider quota. No catalogue refresh runs during deployment.

The built-in café, street and keyboard loops are locally synthesized audio assets. Private MP3 or WAV uploads can also be used. No external sound-effects service is needed.

## Checks

From `apps/api`, run `uv run pytest tests/test_studio.py tests/test_studio_engine.py tests/test_studio_migration.py`. From `apps/web`, run `pnpm test`. To exercise the real UI with fixture API responses, start Vite on port 5183 and run `node tests/audio-studio.browser.mjs`. Set `STUDIO_QA_URL` for a different server and `STUDIO_QA_OUTPUT` for a different screenshot directory. That browser check uses no live account, provider credits or database writes.

