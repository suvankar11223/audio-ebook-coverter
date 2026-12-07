# Current upload update — 8 December 2026

Upload now asks only for the recording file, an optional title and recording permission. Speaker, occasion, common terms and remembered-speaker fields are removed. Category/design/privacy choices are under Customize. The picker shows all files, with extension/size validation after selection, including MP4 videos. There are no accounts or login screens; private browser workspaces and optional saved access links separate customers. Earlier implementation notes below are historical where they differ.

# Ease of use upgrades

Recording setup now asks for a file, an optional title, category, permission, and privacy choice. Style and template settings are inside Customize. Outside Customize, spiritual recordings use the spiritual template and other categories use classic. An omitted title comes from the filename. OGG, Opus, and WebM are accepted alongside MP3/WAV/M4A/MP4, so exported voice notes can be selected in the normal file picker.

Private mode is persisted per recording and blocks cloud transcription, AI knowledge suggestions, chapter drafts, and transcription retries on the server. It allows local FFmpeg preparation and manual editorial work. Permission is required at upload. Older projects without a recorded permission choice are blocked from cloud processing. Private mode means no audio or transcript is sent to AI providers; the interface now serves bundled OFL-licensed fonts locally.

Speaker, occasion, and spelling hints are saved per project. Optional Remember on this device stores these three values in browser localStorage for the next upload, and clearing the checkbox removes that remembered entry. These hints are supplied to editorial AI requests as user-provided context, not as additional source facts. There are no user accounts or shared series profiles yet.

Transcript review defaults to passages not yet marked human reviewed. No provider confidence threshold or name/verse detector has been calibrated, so this filter is explicitly unfinished review rather than a promise that every uncertain passage was detected. Each passage offers up to five seconds of audio. Paragraph source chips play the first cited source interval. Paragraphs with multiple disjoint citations retain all their time references but do not concatenate audio clips.

Editing transcript text or manuscript paragraphs saves a database snapshot before the change. History offers restore, and restoring also snapshots the current text so it can be reversed again. Keep original words replaces a paragraph with its cited transcript in chronological order and preserves the previous literary text in History. It does not recover audio words that were omitted from the transcript. New chapters, knowledge entries, and project deletion do not yet have undo.

Short paragraphs can be downloaded as PNG quote cards containing the paragraph and book title. The card never silently truncates a long paragraph: it asks for a shorter selection. Font shaping and mobile downloads still require visual validation on target devices. There is no automatic social posting or public audio sharing.

The editor displays the book title while waiting, and real saved chapters appear as they are added. Status copy describes the active task rather than claiming an estimated accuracy or a fabricated completion percentage. Automatic chapter streaming and a full autonomous Make my book pipeline remain future work.

Direct WhatsApp account import and operating-system share-sheet intake are not implemented. This version supports selecting downloaded or exported voice-note files. Mobile access to this local-only server requires a separately secured deployment; the service remains bound to localhost.
