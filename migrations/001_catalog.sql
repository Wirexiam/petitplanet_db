-- Старая база без user_version переносится повторным импортом источников.
CREATE TABLE releases(revision INTEGER PRIMARY KEY, version TEXT NOT NULL, unity TEXT NOT NULL, platform TEXT NOT NULL);
CREATE TABLE build(key TEXT PRIMARY KEY,value,source TEXT NOT NULL);
CREATE TABLE files(name TEXT,extension TEXT,path TEXT PRIMARY KEY,bytes INTEGER CHECK(bytes>=0),
 chunks INTEGER,manifest_md5 TEXT,scan TEXT,sha256 TEXT NOT NULL);
CREATE TABLE chunks(chunk_id TEXT,path TEXT REFERENCES files,offset INTEGER,bytes INTEGER,packed INTEGER,PRIMARY KEY(path,offset));
CREATE TABLE media(kind TEXT,id TEXT,language TEXT,path TEXT REFERENCES files,offset INTEGER,bytes INTEGER,PRIMARY KEY(path,offset,kind,id,language));
CREATE TABLE versions(path TEXT PRIMARY KEY,package TEXT,bytes INTEGER,md5 TEXT);
CREATE TABLE packages(path TEXT,package INTEGER,type INTEGER,installed INTEGER,PRIMARY KEY(path,package));
CREATE TABLE assemblies(name TEXT PRIMARY KEY,source TEXT);
CREATE TABLE startup(method TEXT,class TEXT,namespace TEXT,assembly TEXT,load_type INTEGER,source TEXT);
CREATE TABLE configs(source TEXT,key TEXT,value TEXT,PRIMARY KEY(source,key));
CREATE TABLE audio(path TEXT PRIMARY KEY REFERENCES files,channels INTEGER,sample_rate INTEGER,sample_bits INTEGER,frames INTEGER);
CREATE TABLE videos(name TEXT,topic TEXT,path TEXT PRIMARY KEY REFERENCES files,bytes INTEGER,tutorial INTEGER,
 width INTEGER,height INTEGER,frames INTEGER,fps_n INTEGER,fps_d INTEGER,codec INTEGER);
CREATE TABLE assets(source TEXT PRIMARY KEY,path TEXT UNIQUE REFERENCES files);
CREATE TABLE dependencies(source TEXT REFERENCES assets,file_id INTEGER,target TEXT,PRIMARY KEY(source,file_id));
CREATE TABLE objects(name TEXT,type TEXT,source TEXT REFERENCES assets,path_id INTEGER,class_id INTEGER,
 offset INTEGER,bytes INTEGER,sha256 TEXT,PRIMARY KEY(source,path_id));
CREATE INDEX object_type ON objects(class_id,name);
CREATE TABLE edges(source TEXT,path_id INTEGER,relation TEXT,target TEXT,target_id INTEGER,
 PRIMARY KEY(source,path_id,relation,target,target_id),
 FOREIGN KEY(source,path_id) REFERENCES objects,FOREIGN KEY(target,target_id) REFERENCES objects);
CREATE INDEX edges_target ON edges(target,target_id,relation);
CREATE TABLE unresolved(source TEXT,path_id INTEGER,relation TEXT,target TEXT,target_id INTEGER,
 FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE script_info(source TEXT,path_id INTEGER,topic TEXT,class TEXT,namespace TEXT,assembly TEXT,
 PRIMARY KEY(source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE INDEX scripts_assembly ON script_info(assembly,namespace,class);
CREATE VIEW scripts AS SELECT o.name,s.topic,s.class,s.namespace,s.assembly,o.source,o.path_id,
 (SELECT count(*) FROM edges e WHERE e.relation='script' AND e.target=o.source AND e.target_id=o.path_id) refs
 FROM script_info s JOIN objects o USING(source,path_id);
CREATE VIEW bindings AS SELECT o.name,e.source,e.path_id,e.target script_source,e.target_id script_id
 FROM edges e JOIN objects o ON e.target=o.source AND e.target_id=o.path_id WHERE e.relation='script';
CREATE VIEW insect_fight AS SELECT * FROM scripts WHERE name LIKE '%InsectFight%';
CREATE TABLE textures(name TEXT,width INTEGER,height INTEGER,format INTEGER,source TEXT,path_id INTEGER,
 stream TEXT,stream_offset INTEGER,stream_bytes INTEGER,PRIMARY KEY(source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE sprites(name TEXT,x REAL,y REAL,width REAL,height REAL,source TEXT,path_id INTEGER,
 PRIMARY KEY(source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE images(name TEXT,kind TEXT,preview TEXT,width INTEGER,height INTEGER,source TEXT,path_id INTEGER,
 PRIMARY KEY(source,path_id));
CREATE TABLE texts(name TEXT,format TEXT,source TEXT,path_id INTEGER,bytes INTEGER,content TEXT,
 PRIMARY KEY(source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE translations(key TEXT,locale TEXT,value TEXT,source TEXT,path_id INTEGER,scope TEXT,
 PRIMARY KEY(source,path_id,key),FOREIGN KEY(source,path_id) REFERENCES texts);
CREATE INDEX locale_index ON translations(scope,locale,key);
CREATE VIEW dictionary AS SELECT key,
 max(CASE WHEN locale='ru' THEN value END) ru,max(CASE WHEN locale='en' THEN value END) en,
 max(CASE WHEN locale='ja' THEN value END) ja,max(CASE WHEN locale='zh-cn' THEN value END) zh
 FROM translations WHERE scope='sdk_ui' GROUP BY key HAVING ru IS NOT NULL;
CREATE TABLE lua(signature TEXT,file TEXT,line INTEGER,source TEXT,path_id INTEGER,
 PRIMARY KEY(source,path_id,line),FOREIGN KEY(source,path_id) REFERENCES texts);
PRAGMA user_version=1;
