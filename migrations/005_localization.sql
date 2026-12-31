CREATE TABLE localization_sources(
 source TEXT PRIMARY KEY, path TEXT NOT NULL REFERENCES files, sha256 TEXT NOT NULL,
 layout TEXT NOT NULL, revision INTEGER NOT NULL REFERENCES releases);
CREATE TABLE official_strings(
 text TEXT NOT NULL CHECK(length(trim(text))>0), locale TEXT NOT NULL CHECK(length(locale)>0),
 collection TEXT NOT NULL, text_id TEXT NOT NULL, source TEXT NOT NULL REFERENCES localization_sources,
 locator TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'fact' REFERENCES statuses CHECK(status='fact'),
 PRIMARY KEY(collection,locale,text_id));
CREATE TABLE localization_links(
 text_id TEXT NOT NULL, collection TEXT NOT NULL, locale TEXT NOT NULL,
 speaker_id TEXT, quest_id TEXT, line_id TEXT, source TEXT NOT NULL REFERENCES localization_sources,
 locator TEXT NOT NULL, PRIMARY KEY(source,locator,collection,locale,text_id),
 CHECK(speaker_id IS NOT NULL OR quest_id IS NOT NULL OR line_id IS NOT NULL));
CREATE INDEX localization_character ON localization_links(speaker_id,quest_id);
CREATE INDEX localization_target ON localization_links(collection,locale,text_id);
-- Допустимы ссылки на отсутствующую строку. Не связывать по совпадению текста.
CREATE VIEW localized_lines AS
 SELECT s.text,l.locale,l.collection,l.text_id,l.speaker_id,l.quest_id,l.line_id,l.source,l.locator,
 s.source text_source,s.locator text_locator,CASE WHEN s.text IS NULL THEN 'verify' ELSE 'fact' END status
 FROM localization_links l LEFT JOIN official_strings s USING(collection,locale,text_id);
CREATE VIEW transcriptions AS
 SELECT CASE m.model WHEN 'small' THEN v.transcript ELSE v.alternative END text,
 'en-US' locale, v.path,v.offset,v.id,v.sha256,m.model,m.sha256 model_sha,
 CASE m.model WHEN 'small' THEN v.model_score ELSE v.alt_score END score,v.status,(SELECT value FROM build WHERE key='revision') revision
 FROM voice_readings v CROSS JOIN voice_models m WHERE m.model IN ('tiny','small');
CREATE TABLE machine_translations(
 text TEXT NOT NULL, locale TEXT NOT NULL, engine TEXT NOT NULL, path TEXT NOT NULL, offset INTEGER NOT NULL,
 model TEXT NOT NULL REFERENCES voice_models, input_sha TEXT NOT NULL, source TEXT NOT NULL, locator INTEGER NOT NULL,
 revision INTEGER NOT NULL REFERENCES releases, status TEXT NOT NULL DEFAULT 'verify' REFERENCES statuses CHECK(status='verify'),
 PRIMARY KEY(path,offset,model,locale,engine),FOREIGN KEY(path,offset) REFERENCES voice_readings);
CREATE TABLE subtitle_ocr(
 text TEXT NOT NULL, locale TEXT NOT NULL, engine TEXT NOT NULL, image_sha TEXT NOT NULL, frame TEXT NOT NULL,
 time_ms INTEGER NOT NULL CHECK(time_ms>=0), confidence REAL CHECK(confidence BETWEEN 0 AND 1),
 source TEXT NOT NULL, locator INTEGER NOT NULL, revision INTEGER NOT NULL REFERENCES releases,
 status TEXT NOT NULL DEFAULT 'verify' REFERENCES statuses CHECK(status='verify'),
 PRIMARY KEY(image_sha,frame,time_ms,locale,engine,locator,source));
CREATE VIEW text_layers AS
 SELECT 'official' layer,count(*) entries,count(DISTINCT locale) languages,'official_strings' source FROM official_strings
 UNION ALL SELECT 'asr',count(*),count(DISTINCT locale),'transcriptions' FROM transcriptions
 UNION ALL SELECT 'mt',count(*),count(DISTINCT locale),'machine_translations' FROM machine_translations
 UNION ALL SELECT 'ocr',count(*),count(DISTINCT locale),'subtitle_ocr' FROM subtitle_ocr;
CREATE TABLE localization_audit(
 category TEXT NOT NULL,path TEXT NOT NULL REFERENCES files,entries INTEGER NOT NULL,
 detail TEXT NOT NULL,PRIMARY KEY(category,path));
CREATE TABLE package_languages(
 language TEXT NOT NULL, language_id INTEGER NOT NULL, folder TEXT NOT NULL, path TEXT NOT NULL REFERENCES files,
 entries INTEGER NOT NULL, PRIMARY KEY(path,language_id));
CREATE VIEW localization_scripts AS
 SELECT s.name,s.class,s.namespace,s.assembly,s.source,s.path_id,s.refs,
 (SELECT count(*) FROM resource_refs r WHERE r.target=s.source AND r.target_id=s.path_id) incoming,
 (SELECT count(*) FROM resource_paths r WHERE r.source=s.source AND r.path_id=s.path_id) paths
 FROM scripts s WHERE s.name LIKE '%TextMap%' OR s.class LIKE '%TextMap%' OR
 s.namespace LIKE '%Localization%' OR s.name LIKE '%Subtitle%' OR
 (s.namespace LIKE 'miHoYo.HYG%' AND (s.class LIKE '%Dialog%' OR s.class LIKE '%Talk%'));
PRAGMA user_version=5;
