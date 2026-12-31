CREATE TABLE structures(name TEXT,kind TEXT,pointer TEXT,rank INTEGER CHECK(rank IN (1,2)),
 row_count INTEGER,width INTEGER,source TEXT,path_id INTEGER,PRIMARY KEY(source,path_id,pointer),
 FOREIGN KEY(source,path_id) REFERENCES texts);
CREATE TABLE dialogue_lines(text TEXT,speaker TEXT,line_id TEXT,locale TEXT,next_id TEXT,
 position INTEGER,source TEXT,path_id INTEGER,PRIMARY KEY(source,path_id,locale,line_id),
 FOREIGN KEY(source,path_id) REFERENCES texts);
CREATE TABLE resource_paths(resource TEXT,source TEXT,path_id INTEGER,manager TEXT,manager_id INTEGER,
 ordinal INTEGER,PRIMARY KEY(manager,manager_id,ordinal),FOREIGN KEY(manager,manager_id) REFERENCES objects,
 FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE INDEX path_target ON resource_paths(source,path_id);
CREATE TABLE resource_refs(source TEXT,path_id INTEGER,target TEXT,target_id INTEGER,
 PRIMARY KEY(source,path_id,target,target_id),FOREIGN KEY(source,path_id) REFERENCES objects,
 FOREIGN KEY(target,target_id) REFERENCES objects);
CREATE INDEX ref_target ON resource_refs(target,target_id);
CREATE TABLE ui_labels(text TEXT,component TEXT,scope TEXT,source TEXT,path_id INTEGER,field_offset INTEGER,
 PRIMARY KEY(source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE sprite_flags(name TEXT,word INTEGER,packed INTEGER,packing_mode INTEGER,rotation INTEGER,
 mesh_type INTEGER,reserved INTEGER,source TEXT,path_id INTEGER,PRIMARY KEY(source,path_id),
 FOREIGN KEY(source,path_id) REFERENCES sprites);
CREATE TABLE voice_readings(transcript TEXT,alternative TEXT,agreement INTEGER,model_score REAL,alt_score REAL,
 silence REAL,path TEXT,id TEXT,offset INTEGER,bytes INTEGER,sha256 TEXT,samples INTEGER,status TEXT REFERENCES statuses,
 PRIMARY KEY(path,offset),FOREIGN KEY(path) REFERENCES files);
CREATE TABLE speech_lines(transcript TEXT,path TEXT,id TEXT,offset INTEGER,bytes INTEGER,
 sha256 TEXT UNIQUE,samples INTEGER,status TEXT REFERENCES statuses,normalized TEXT PRIMARY KEY,
 FOREIGN KEY(path,offset) REFERENCES voice_readings);
CREATE UNIQUE INDEX reading_id ON voice_readings(id);
CREATE TABLE voice_models(model TEXT PRIMARY KEY,sha256 TEXT NOT NULL);
CREATE TABLE content_evidence(subject TEXT,kind TEXT,label TEXT,description TEXT,path TEXT,offset INTEGER,
 status TEXT REFERENCES statuses,PRIMARY KEY(subject,kind,path,offset),
 FOREIGN KEY(path,offset) REFERENCES voice_readings);
CREATE TABLE item_claims(subject TEXT,attribute TEXT,value INTEGER NOT NULL,unit TEXT,
 path TEXT,offset INTEGER,status TEXT REFERENCES statuses,kind TEXT DEFAULT 'item' CHECK(kind='item'),
 PRIMARY KEY(subject,attribute,path,offset),
 FOREIGN KEY(subject,kind,path,offset) REFERENCES content_evidence);
CREATE VIEW corroborated_claims AS
 SELECT i.subject,i.attribute,i.value,i.unit,count(DISTINCT v.sha256) AS clips
 FROM item_claims i JOIN voice_readings v USING(path,offset)
 GROUP BY i.subject,i.attribute,i.value,i.unit HAVING count(DISTINCT v.sha256)>=2;
CREATE TABLE coverage(stage TEXT PRIMARY KEY,lines INTEGER,characters INTEGER,attributions INTEGER,
 items INTEGER,names_descriptions INTEGER,images INTEGER,story INTEGER);
PRAGMA user_version=4;
