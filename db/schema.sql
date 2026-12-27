-- SLK database schema (MySQL 8). See CONTRACT.md. Idempotent: safe to run on every job start.
CREATE TABLE IF NOT EXISTS bias (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  pair          VARCHAR(16)  NOT NULL,
  story         CHAR(1)      NOT NULL,              -- M / W / D
  side          VARCHAR(4)   NOT NULL,              -- BUY / SELL
  status        VARCHAR(16)  NOT NULL,              -- TAPPED / CONFIRMED / TARGET_HIT / INVALIDATED / ENDED_FLIP / CANCELLED
  level_kind    VARCHAR(8)   NULL,                  -- A / V / OC / flip
  level         DOUBLE       NULL,
  point_b       DOUBLE       NULL,
  target        DOUBLE       NULL,
  invalidation  DOUBLE       NULL,
  tap_time      DATETIME     NOT NULL,              -- UTC, start of the origin-TF tap candle
  confirm_time  DATETIME     NULL,                  -- UTC
  no_trade      TINYINT(1)   NOT NULL DEFAULT 0,   -- 1 = do not trade (e.g. D story while M and W disagree)
  no_trade_reason VARCHAR(64) NULL,                 -- why (e.g. "M/W conflict")
  rule          VARCHAR(32)  NULL,                  -- standard / sweep_start / flip / alignment / cadjpy (+overlap)
  end_reason    VARCHAR(200) NULL,                  -- why the story ended (target / invalidated / flip ...)
  breakout_time DATETIME     NULL,                  -- UTC, open of the confirm-TF candle that broke point B
  next_day      TINYINT(1)   NULL,                  -- Next Day Rule: 1 = breakout after the rejection candle closed
  retrace       TINYINT(1)   NULL,                  -- 1 = closed back beyond B later on the breakout day (warning)
  level_src     VARCHAR(8)   NULL,                  -- shape that drew the line: A / V / OC (a flip keeps its shape)
  level_candle  DATETIME     NULL,                  -- UTC, start of the origin candle whose close is the line
  chain         VARCHAR(24)  NULL,                  -- timeframes in line, e.g. W1->D1->H4 (W trend agrees) or D1->H4
  trend         VARCHAR(8)   NULL,                  -- origin-TF structure trend at the tap (up/down/range); against side = pullback
  cont_breaks   TEXT         NULL,                  -- continuation breaks after the external break: 'level@UTC time;...'
  line_end      DATETIME     NULL,                  -- after the target: origin candle start that closed back through the level
  updated_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_bias (pair, story, tap_time),
  KEY ix_bias_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS entries (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  bias_id     BIGINT       NULL,
  pair        VARCHAR(16)  NOT NULL,
  tf          VARCHAR(4)   NULL,
  side        VARCHAR(4)   NULL,
  model       VARCHAR(16)  NOT NULL DEFAULT 'continuation',  -- entry model: continuation / qmr
  entry       DOUBLE       NULL,
  stop        DOUBLE       NULL,
  tp1         DOUBLE       NULL,
  tp2         DOUBLE       NULL,
  status      VARCHAR(16)  NOT NULL DEFAULT 'PENDING',  -- PENDING / APPROVED / TRIGGERED / MISSED / CANCELLED, then paper outcome TP1_HIT / TP2_HIT / SL_HIT / EXPIRED
  created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  alerted_at  DATETIME     NULL,
  filled_at   DATETIME     NULL,                  -- UTC start of the H1 bar that filled the limit (paper)
  result_r    DOUBLE       NULL,                  -- paper R, TP1 variant (exit at TP1 / stop / timeout)
  result_r_tp2 DOUBLE      NULL,                  -- paper R, TP2 variant (hold for TP2), NULL until resolved
  hit_price   DOUBLE       NULL,                  -- level the status names (stop / TP1 / TP2 / timeout close)
  closed_at   DATETIME     NULL,                  -- UTC start of the H1 bar where tracking ended
  KEY ix_entries_bias (bias_id),
  CONSTRAINT fk_entries_bias FOREIGN KEY (bias_id) REFERENCES bias(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS orders (
  id                   BIGINT AUTO_INCREMENT PRIMARY KEY,
  entry_id             BIGINT       NULL,
  client_order_id      VARCHAR(64)  NOT NULL,
  ctrader_position_id  BIGINT       NULL,
  volume               DOUBLE       NULL,
  status               VARCHAR(16)  NULL,
  opened_at            DATETIME     NULL,
  closed_at            DATETIME     NULL,
  pnl                  DOUBLE       NULL,
  UNIQUE KEY uq_client_order (client_order_id),
  KEY ix_orders_entry (entry_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- structure trend of each pair's story TF at the last run (standing bias: a BOS changes it, slk/standing.py)
CREATE TABLE IF NOT EXISTS tf_state (
  pair       VARCHAR(16) NOT NULL,
  story      CHAR(1)     NOT NULL,
  trend      VARCHAR(8)  NOT NULL,
  updated_at TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (pair, story)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS settings (
  k  VARCHAR(64) PRIMARY KEY,
  v  TEXT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS runs (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  job          VARCHAR(32)  NOT NULL,
  planned_at   DATETIME     NULL,
  started_at   DATETIME     NULL,
  finished_at  DATETIME     NULL,
  ok           TINYINT(1)   NULL,
  note         TEXT         NULL,
  KEY ix_runs_job (job, started_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- defaults (never overwrite values the user already set)
INSERT IGNORE INTO settings (k, v) VALUES
  ('kill_switch', 'off'),
  ('auto_trade', 'off'),
  ('risk_pct', '0.5'),
  ('stories', 'D,W,M');

-- entries.model came later: add it to an existing table (MySQL 8 has no ADD COLUMN IF NOT EXISTS).
-- Idempotent: the ALTER only runs when the column is missing, otherwise a no-op DO 0 runs.
SET @slk_add_model = (SELECT IF(COUNT(*) = 0,
  'ALTER TABLE entries ADD COLUMN model VARCHAR(16) NOT NULL DEFAULT ''continuation'' AFTER side',
  'DO 0') FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'entries' AND COLUMN_NAME = 'model');
PREPARE slk_add_model_stmt FROM @slk_add_model;
EXECUTE slk_add_model_stmt;
DEALLOCATE PREPARE slk_add_model_stmt;

-- Shared public economic calendar cache and per-user notification receipts.
CREATE TABLE IF NOT EXISTS news_cache (
 id TINYINT PRIMARY KEY,
 payload LONGTEXT NOT NULL,
 fetched_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS news_deliveries (
 user_id BIGINT NOT NULL,
 event_key VARCHAR(96) NOT NULL,
 created_at BIGINT NOT NULL,
 claimed_at BIGINT NOT NULL DEFAULT 0,
 sent_at BIGINT NULL,
 PRIMARY KEY (user_id,event_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Workspace component: browser_auth
-- Global auth tables: account identity always originates in verified Telegram initData.
CREATE TABLE IF NOT EXISTS web_auth_codes (
 code_hash CHAR(64) PRIMARY KEY,
 user_id BIGINT NOT NULL,
 client VARCHAR(16) NOT NULL,
 created_at BIGINT NOT NULL,
 expires_at BIGINT NOT NULL,
 used_at BIGINT NULL,
 KEY ix_auth_code_expiry (expires_at),
 KEY ix_auth_code_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS browser_sessions (
 id CHAR(32) PRIMARY KEY,
 token_hash CHAR(64) NOT NULL UNIQUE,
 user_id BIGINT NOT NULL,
 client VARCHAR(16) NOT NULL,
 name VARCHAR(80) NOT NULL,
 created_at BIGINT NOT NULL,
 expires_at BIGINT NOT NULL,
 revoked_at BIGINT NULL,
 KEY ix_browser_user (user_id, expires_at),
 KEY ix_browser_expiry (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS auth_rate_limits (
 k CHAR(64) PRIMARY KEY,
 attempts INT NOT NULL,
 expires_at BIGINT NOT NULL,
 KEY ix_auth_rate_expiry (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Workspace component: user_alerts
-- Manual watches are shared tables with explicit user_id ownership, never rewritten by tenancy.
CREATE TABLE IF NOT EXISTS manual_alert_users (
 user_id BIGINT PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS manual_alerts (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 pair VARCHAR(12) NOT NULL,
 `condition` VARCHAR(24) NOT NULL,
 timeframe VARCHAR(4) NOT NULL,
 side VARCHAR(8) NOT NULL,
 level DOUBLE NOT NULL,
 engulfing TINYINT(1) NOT NULL DEFAULT 0,
 note VARCHAR(300) NOT NULL DEFAULT '',
 options_json TEXT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
 created_at BIGINT NOT NULL,
 expires_at BIGINT NOT NULL,
 last_checked BIGINT NOT NULL,
 last_attempt BIGINT NOT NULL DEFAULT 0,
 last_quote DOUBLE NULL,
 quote_time BIGINT NULL,
 event_time BIGINT NULL,
 event_payload TEXT NULL,
 lease_token CHAR(32) NULL,
 lease_until BIGINT NOT NULL DEFAULT 0,
 sent_at BIGINT NULL,
 error VARCHAR(160) NULL,
 KEY ix_manual_user (user_id,created_at),
 KEY ix_manual_due (status,last_attempt),
 KEY ix_manual_expiry (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Successfully delivered immutable event anchors, bounded by count and age at ACK.
CREATE TABLE IF NOT EXISTS manual_alert_events (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 watch_id BIGINT NOT NULL,
 pair VARCHAR(12) NOT NULL,
 event_time BIGINT NOT NULL,
 model VARCHAR(24) NOT NULL,
 timeframe VARCHAR(8) NOT NULL,
 side VARCHAR(8) NOT NULL,
 level DOUBLE NULL,
 event_payload TEXT NOT NULL,
 sent_at BIGINT NOT NULL,
 UNIQUE KEY uq_manual_event (user_id,watch_id,event_time,model,timeframe,side),
 KEY ix_manual_event_user (user_id,id),
 KEY ix_manual_event_age (sent_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Workspace component: journal_replay
-- Journal rows are scoped explicitly, including the legacy owner.
CREATE TABLE IF NOT EXISTS trade_journal (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 source_kind VARCHAR(12) NOT NULL,
 source_id BIGINT NULL,
 pair VARCHAR(12) NOT NULL,
 side VARCHAR(4) NOT NULL,
 entry DOUBLE NULL,
 stop DOUBLE NULL,
 target DOUBLE NULL,
 result_r DOUBLE NULL,
 outcome VARCHAR(12) NOT NULL DEFAULT 'OPEN',
 notes TEXT NOT NULL,
 created_at BIGINT NOT NULL,
 updated_at BIGINT NOT NULL,
 KEY ix_journal_user (user_id,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Global shared, compressed H1 month chunks; never copied per user.
CREATE TABLE IF NOT EXISTS replay_candles (
 pair VARCHAR(12) NOT NULL,
 month CHAR(7) NOT NULL,
 payload MEDIUMBLOB NOT NULL,
 provider VARCHAR(16) NOT NULL,
 bytes INT NOT NULL,
 covered_until BIGINT NOT NULL,
 updated_at BIGINT NOT NULL,
 PRIMARY KEY(pair,month),
 KEY ix_replay_age(updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS replay_requests (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 pair VARCHAR(12) NOT NULL,
 lo BIGINT NOT NULL,
 hi BIGINT NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'QUEUED',
 created_at BIGINT NOT NULL,
 updated_at BIGINT NOT NULL,
 UNIQUE KEY uq_replay_request(user_id,pair,lo,hi),
 KEY ix_replay_queue(status,created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Separate user-owned Bishop paper integration.

CREATE TABLE IF NOT EXISTS bishop_app_entries (
 user_id BIGINT NOT NULL, signal_id VARCHAR(64) NOT NULL, pair VARCHAR(16) NOT NULL,
 status VARCHAR(24) NOT NULL, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL,
 payload MEDIUMTEXT NOT NULL, PRIMARY KEY(user_id,signal_id),
 KEY ix_bishop_user_time(user_id,created_at), KEY ix_bishop_pair(user_id,pair)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS bishop_app_state (
 user_id BIGINT NOT NULL, pair VARCHAR(16) NOT NULL, activated_at BIGINT NOT NULL,
 checked_at BIGINT NOT NULL DEFAULT 0, note VARCHAR(200) NOT NULL DEFAULT '',
 PRIMARY KEY(user_id,pair)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS bishop_app_outbox (
 user_id BIGINT NOT NULL, event_id VARCHAR(128) NOT NULL, payload TEXT NOT NULL,
 sent_at BIGINT NULL, lease_until BIGINT NOT NULL DEFAULT 0, lease_token VARCHAR(32) NULL,
 PRIMARY KEY(user_id,event_id), KEY ix_bishop_delivery(sent_at,lease_until)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Private human assessments of frozen research setups. One editable report per user/setup.
CREATE TABLE IF NOT EXISTS research_setup_reports (
 user_id BIGINT NOT NULL,
 setup_id VARCHAR(160) NOT NULL,
 payload MEDIUMTEXT NOT NULL,
 created_at BIGINT NOT NULL,
 updated_at BIGINT NOT NULL,
 PRIMARY KEY (user_id,setup_id),
 KEY ix_research_reports_user_time (user_id,updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS demo_account_review_state (user_id BIGINT NOT NULL, account_id VARCHAR(64) NOT NULL, broker_position_id VARCHAR(64) NOT NULL, payload LONGTEXT NOT NULL, updated_at BIGINT NOT NULL, PRIMARY KEY(user_id,account_id,broker_position_id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
