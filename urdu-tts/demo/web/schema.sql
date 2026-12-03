-- BOL TTS demo: everything the page shows lives here. upload.mjs fills it; api/ reads it.
CREATE TABLE IF NOT EXISTS voices (
    id        text PRIMARY KEY,           -- e.g. rasa_female, bol_esha, real_rasa_female
    name      text NOT NULL,
    base      text,                       -- model it starts from
    data      text,                       -- what it was trained on
    seen_set  text,                       -- the sentence set it was trained on (NULL = none)
    is_real   boolean NOT NULL DEFAULT false,  -- a real recording, not a TTS voice
    color     text,
    sort      int NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sentence_sets (
    id    text PRIMARY KEY,               -- e.g. seen_esha, unseen
    name  text NOT NULL,
    note  text,
    sort  int NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sentences (
    set_id  text NOT NULL REFERENCES sentence_sets(id) ON DELETE CASCADE,
    id      text NOT NULL,
    text    text NOT NULL,
    sort    int NOT NULL DEFAULT 0,
    PRIMARY KEY (set_id, id)
);

CREATE TABLE IF NOT EXISTS samples (
    id           bigserial PRIMARY KEY,
    voice_id     text NOT NULL REFERENCES voices(id) ON DELETE CASCADE,
    set_id       text NOT NULL,
    sentence_id  text NOT NULL,
    cer          real,                     -- Whisper character error rate, 0..1
    mime         text NOT NULL DEFAULT 'audio/mpeg',
    audio        bytea NOT NULL,
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (voice_id, set_id, sentence_id),
    FOREIGN KEY (set_id, sentence_id) REFERENCES sentences(set_id, id) ON DELETE CASCADE
);
