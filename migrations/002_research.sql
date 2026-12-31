CREATE TABLE statuses(code TEXT PRIMARY KEY,label TEXT UNIQUE);
CREATE TABLE categories(code TEXT PRIMARY KEY,label TEXT,parent TEXT REFERENCES categories);
CREATE TABLE tags(source TEXT,path_id INTEGER,category TEXT REFERENCES categories,field TEXT,matched TEXT,
 status TEXT REFERENCES statuses,PRIMARY KEY(source,path_id,category),FOREIGN KEY(source,path_id) REFERENCES script_info);
CREATE INDEX category_lookup ON tags(category,source,path_id);
CREATE TABLE video_tags(path TEXT REFERENCES videos,category TEXT REFERENCES categories,matched TEXT,
 status TEXT REFERENCES statuses,PRIMARY KEY(path,category));
CREATE TABLE persona(module TEXT PRIMARY KEY,source TEXT,path_id INTEGER,status TEXT REFERENCES statuses,
 FOREIGN KEY(source,path_id) REFERENCES script_info);
CREATE TABLE notes(title TEXT,description TEXT,status TEXT REFERENCES statuses,source TEXT,path_id INTEGER,
 PRIMARY KEY(title,source,path_id),FOREIGN KEY(source,path_id) REFERENCES objects);
CREATE TABLE fingerprints(revision INTEGER REFERENCES releases,kind TEXT,locator TEXT,sha256 TEXT,
 PRIMARY KEY(revision,kind,locator));
CREATE VIEW changes AS
 WITH pairs AS (SELECT revision,lag(revision) OVER (ORDER BY revision) previous FROM releases),
 keys AS (SELECT p.revision,p.previous,f.kind,f.locator FROM pairs p JOIN fingerprints f
 ON f.revision IN (p.previous,p.revision) WHERE p.previous IS NOT NULL GROUP BY 1,2,3,4)
 SELECT k.*,case when a.sha256 IS NULL THEN 'added' WHEN b.sha256 IS NULL THEN 'removed' ELSE 'modified' END change
 FROM keys k LEFT JOIN fingerprints a ON (a.revision,a.kind,a.locator)=(k.previous,k.kind,k.locator)
 LEFT JOIN fingerprints b ON (b.revision,b.kind,b.locator)=(k.revision,k.kind,k.locator)
 WHERE a.sha256 IS NOT b.sha256;
CREATE VIRTUAL TABLE search USING fts5(section UNINDEXED,position UNINDEXED,source UNINDEXED,
 status UNINDEXED,body, tokenize='unicode61');
PRAGMA user_version=2;
