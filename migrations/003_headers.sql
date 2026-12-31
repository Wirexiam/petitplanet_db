CREATE TABLE audio_headers(
 kind TEXT, id TEXT, language TEXT, path TEXT, offset INTEGER,
 header TEXT, codec INTEGER, channels INTEGER, sample_rate INTEGER, bank_version INTEGER, bank_id INTEGER,
 PRIMARY KEY(path,offset,kind,id,language),
 FOREIGN KEY(path,offset,kind,id,language) REFERENCES media(path,offset,kind,id,language)
);
CREATE INDEX audio_rate ON audio_headers(sample_rate,channels);
-- Лексические совпадения не включаются в граф сериализованных ссылок.
CREATE VIEW persona_mentions AS
 SELECT p.module,s.name,s.source,s.path_id,
 CASE WHEN p.module='Gem' THEN 'hypothesis' ELSE 'mention' END status
 FROM persona p JOIN scripts s ON
 (s.name LIKE 'ConfigVar%' OR s.name LIKE 'CfgBT%' OR s.name='NpcPersonaGameModule.Qte.ViewData')
 AND instr(lower(s.name),lower(CASE WHEN p.module='Gem' THEN 'Gemstone' ELSE p.module END))>0
 AND s.assembly='Assembly-CSharp';
PRAGMA user_version=3;
