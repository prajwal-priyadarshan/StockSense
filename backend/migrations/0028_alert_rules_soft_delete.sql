-- Alert rules are deleted softly (REMAINING-WORK G-20): fired alerts and sentinel state keep
-- pointing at the rule they came from, so the row stays and is hidden instead.
ALTER TABLE app.alert_rules ADD COLUMN deleted_at TIMESTAMPTZ;
