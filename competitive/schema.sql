PRAGMA user_version = 1;
CREATE TABLE batches (
 id INTEGER PRIMARY KEY, source_file TEXT NOT NULL, sha256 TEXT NOT NULL,
 imported_utc TEXT NOT NULL, importer TEXT NOT NULL, catalog_version TEXT NOT NULL,
 rows_read INTEGER DEFAULT 0, games_seen INTEGER DEFAULT 0, changed INTEGER DEFAULT 0
);
CREATE TABLE patches (
 label TEXT PRIMARY KEY, major INTEGER NOT NULL, minor INTEGER NOT NULL,
 UNIQUE(major,minor)
);
CREATE TABLE competitions (
 id INTEGER PRIMARY KEY, league TEXT NOT NULL, season INTEGER NOT NULL,
 split TEXT NOT NULL, UNIQUE(league,season,split)
);
CREATE TABLE champions (id INTEGER PRIMARY KEY, oe_name TEXT UNIQUE NOT NULL);
CREATE TABLE games (
 id INTEGER PRIMARY KEY, gameid TEXT NOT NULL UNIQUE,
 batch INTEGER NOT NULL REFERENCES batches, fingerprint TEXT NOT NULL,
 competition INTEGER NOT NULL REFERENCES competitions,
 tournament TEXT, playoffs INTEGER, date TEXT NOT NULL, game_number INTEGER,
 patch_raw TEXT, patch TEXT REFERENCES patches(label),
 first_pick TEXT CHECK(first_pick IN ('Blue','Red')), first_ban TEXT,
 winner TEXT CHECK(winner IN ('Blue','Red')), seconds INTEGER,
 completeness TEXT, source_url TEXT,
 order_status TEXT NOT NULL CHECK(order_status IN
 ('OBSERVED','RECONSTRUCTED','TEAM_ORDER_ONLY','INCOMPLETE','CONFLICT'))
);
CREATE TABLE game_teams (
 game INTEGER REFERENCES games ON DELETE CASCADE,
 side TEXT CHECK(side IN ('Blue','Red')), teamid TEXT, teamname TEXT,
 first_pick_raw TEXT, result_raw TEXT, PRIMARY KEY(game,side)
) WITHOUT ROWID;
CREATE TABLE participants (
 game INTEGER, side TEXT, slot INTEGER, playerid TEXT, playername TEXT,
 role_raw TEXT, role TEXT, champion_raw TEXT, champion INTEGER REFERENCES champions,
 result_raw TEXT, PRIMARY KEY(game,slot),
 FOREIGN KEY(game,side) REFERENCES game_teams ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TABLE draft_actions (
 game INTEGER, side TEXT, kind TEXT CHECK(kind IN ('pick','ban')),
 ordinal INTEGER CHECK(ordinal BETWEEN 1 AND 5), champion_raw TEXT,
 champion INTEGER REFERENCES champions, global_order INTEGER CHECK(global_order BETWEEN 1 AND 20),
 PRIMARY KEY(game,side,kind,ordinal),
 FOREIGN KEY(game,side) REFERENCES game_teams ON DELETE CASCADE
) WITHOUT ROWID;
CREATE UNIQUE INDEX action_order ON draft_actions(game,global_order) WHERE global_order IS NOT NULL;
CREATE TABLE issues (
 game INTEGER REFERENCES games ON DELETE CASCADE,
 reason TEXT, PRIMARY KEY(game,reason)
) WITHOUT ROWID;
CREATE TABLE eligibility (
 game INTEGER PRIMARY KEY REFERENCES games ON DELETE CASCADE,
 picks INTEGER NOT NULL, bans INTEGER NOT NULL, rotations INTEGER NOT NULL,
 matchups INTEGER NOT NULL, synergies INTEGER NOT NULL, positions INTEGER NOT NULL,
 validated_order INTEGER NOT NULL
);
CREATE TABLE revisions (
 batch INTEGER REFERENCES batches, gameid TEXT, fingerprint TEXT NOT NULL,
 PRIMARY KEY(batch,gameid)
) WITHOUT ROWID;
CREATE INDEX patch_date ON games(patch,date);
CREATE INDEX game_competition ON games(competition,patch);
CREATE INDEX champion_role ON participants(champion,role);
CREATE INDEX champion_action ON draft_actions(champion,kind,side,ordinal);
CREATE TABLE preferences (id INTEGER PRIMARY KEY CHECK(id=1), target_patch TEXT);
CREATE VIEW coverage AS
 SELECT g.id,g.gameid,g.patch,g.date,c.league,c.season,c.split,g.tournament,
        g.order_status,g.first_pick,g.winner,e.picks,e.bans,e.rotations,
        e.matchups,e.synergies,e.positions,e.validated_order
 FROM games g JOIN competitions c ON c.id=g.competition JOIN eligibility e ON e.game=g.id;
