# StockSense API

Generated from the gateway's OpenAPI schema by `backend/scripts/export_api_docs`.
Do not edit by hand; CI runs `export_api_docs --check`.
Every route except `/v1/auth/login` requires a bearer token.

Title: StockSense API Gateway

| Method | Path | Summary | Request body | Response |
|---|---|---|---|---|
| GET | `/healthz` | Healthz |  | 200 object |
| GET | `/metrics` | Metrics |  | 200  |
| GET | `/readyz` | Readyz |  | 200  |
| GET | `/v1/agents` | Get Agents |  | 200 AgentRosterModel[] |
| GET | `/v1/agents/disagreements` | Get Disagreements |  | 200 DisagreementModel[] |
| GET | `/v1/agents/stances` | Get Stances |  | 200 AgentStanceModel[] |
| POST | `/v1/alert-rules` | Create Rule | RuleIn | 201 object |
| GET | `/v1/alerts` | List Alerts |  | 200 object[] |
| GET | `/v1/alerts/rules` | List Rules |  | 200 object[] |
| PUT | `/v1/alerts/rules/{rule_id}` | Put Rule | RuleUpdate | 200 object |
| PATCH | `/v1/alerts/rules/{rule_id}` | Toggle Rule | EnabledIn | 200 object |
| DELETE | `/v1/alerts/rules/{rule_id}` | Remove Rule |  | 204  |
| POST | `/v1/alerts/{alert_id}/read` | Mark Read |  | 204  |
| GET | `/v1/analysis/runs/{workflow_id}` | Get Analysis |  | 200 object |
| GET | `/v1/analysis/runs/{workflow_id}/stream` | Stream Analysis |  | 200  |
| POST | `/v1/analysis/{symbol}` | Start Analysis |  | 202 AnalysisStarted |
| POST | `/v1/auth/login` | Login | LoginRequest | 200 LoginResponse |
| POST | `/v1/auth/logout` | Logout | RefreshRequest | 204  |
| POST | `/v1/auth/refresh` | Refresh | RefreshRequest | 200 TokenResponse |
| POST | `/v1/auth/register` | Register | RegisterRequest | 201 RegisterResponse |
| POST | `/v1/auth/session` | Email Login | EmailLoginRequest | 200 TokenResponse |
| GET | `/v1/calibration` | Get Calibration |  | 200 CalibrationResponse |
| POST | `/v1/chat/sessions` | Create Session |  | 201 SessionCreated |
| POST | `/v1/chat/sessions/{session_id}/messages` | Post Message | MessageIn | 200  |
| GET | `/v1/dashboard` | Get Dashboard |  | 200 DashboardResponse |
| GET | `/v1/evidence/{evidence_id}` | Get Evidence |  | 200 object |
| GET | `/v1/me` | Me |  | 200 MeResponse |
| GET | `/v1/me/tenants` | My Tenants |  | 200 MembershipOut[] |
| POST | `/v1/me/tenants` | Create Workspace | WorkspaceRequest | 201 TokenResponse |
| POST | `/v1/me/tenants/{tenant_id}/token` | Switch Tenant |  | 200 TokenResponse |
| GET | `/v1/reliability` | Get Reliability |  | 200 ReliabilityResponse |
| GET | `/v1/screener` | Get Screener |  | 200 ScreenerResponse |
| GET | `/v1/screener/lists/{name}` | Get Ranked List |  | 200 object |
| GET | `/v1/stocks/{symbol}` | Get Stock Page |  | 200 StockPageResponse |
| GET | `/v1/stocks/{symbol}/agents` | Get Stock Agents |  | 200 AgentReportModel[] |
| GET | `/v1/stocks/{symbol}/evidence` | Get Stock Evidence |  | 200 EvidenceModel[] |
| GET | `/v1/stocks/{symbol}/forecasts` | Get Stock Forecasts |  | 200 object[] |
| GET | `/v1/system/status` | Get System Status |  | 200 SystemStatusResponse |
| GET | `/v1/tenant/audit` | Tenant Audit |  | 200 object |
| GET | `/v1/tenant/broker-connections` | List Connections |  | 200 object[] |
| POST | `/v1/tenant/broker-connections` | Connect Broker | BrokerConnectIn | 201 object |
| DELETE | `/v1/tenant/broker-connections/{connection_id}` | Disconnect Broker |  | 204  |
| POST | `/v1/tenant/delete` | Delete Workspace | DeleteIn | 202 object |
| POST | `/v1/tenant/export` | Export Workspace |  | 200 object |
| GET | `/v1/tenant/members` | List Members |  | 200 object[] |
| POST | `/v1/tenant/members` | Add Member | MemberRequest | 201 object |
| PATCH | `/v1/tenant/members/{user_id}` | Change Role | RoleRequest | 204  |
| DELETE | `/v1/tenant/members/{user_id}` | Remove Member |  | 204  |
| GET | `/v1/tenant/support-sessions` | Support Sessions |  | 200 object[] |
| DELETE | `/v1/tenant/support-sessions/{session_id}` | End Support |  | 204  |
| POST | `/v1/tenant/support-sessions/{session_id}/approve` | Approve Support | SupportApproveIn | 200 object |
| GET | `/v1/track-record` | Get Track Record |  | 200 TrackRecordResponse |
| GET | `/v1/watchlist` | Get Watchlist |  | 200 WatchlistResponse |
| PUT | `/v1/watchlist` | Put Watchlist | WatchlistUpdateRequest | 200 WatchlistResponse |

## Schemas

### AgentEvidenceModel

| Field | Type | Required |
|---|---|---|
| `evidence_key` | string | yes |
| `description` | string | yes |
| `direction` | integer | yes |
| `strength` | string | yes |
| `half_life_sessions` | number | yes |
| `day` | string | yes |
| `age_sessions` | integer | yes |
| `sources` | SourceRefModel[] | yes |

### AgentReportModel

| Field | Type | Required |
|---|---|---|
| `agent` | string | yes |
| `status` | string | yes |
| `stance` | string | yes |
| `summary` | string | yes |
| `as_of` | string | yes |
| `scored` | boolean | no |
| `evidence` | AgentEvidenceModel[] | no |
| `metrics` | object | no |
| `data_through` | string/null | no |

### AgentRosterModel

| Field | Type | Required |
|---|---|---|
| `name` | string | yes |
| `title` | string | yes |
| `looks_at` | string | yes |
| `scored` | boolean | yes |
| `trust` | AgentTrustModel[] | yes |
| `reporting` | integer | yes |
| `without_view` | integer | yes |

### AgentStanceModel

| Field | Type | Required |
|---|---|---|
| `symbol` | string | yes |
| `agent` | string | yes |
| `as_of` | string | yes |
| `status` | string | yes |
| `stance` | string | yes |

### AgentTrustModel

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `weight` | number | yes |
| `n_resolved` | integer | yes |

### AnalysisStarted

| Field | Type | Required |
|---|---|---|
| `workflow_id` | string | yes |
| `status` | string | yes |

### BarModel

| Field | Type | Required |
|---|---|---|
| `bar_start` | string | yes |
| `bar_end` | string | yes |
| `open` | number | yes |
| `high` | number | yes |
| `low` | number | yes |
| `close` | number | yes |
| `volume` | integer | yes |
| `vwap` | number/null | no |
| `is_final` | boolean | no |

### BeliefModel

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `issue_date` | string | yes |
| `probabilities` | object | yes |
| `total_weight` | number | yes |
| `no_edge` | boolean | yes |
| `no_edge_reasons` | string[] | yes |
| `top_evidence` | [][] | yes |
| `challenges` | string[] | no |

### BeliefSummaryModel

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `rerate` | number | yes |
| `range` | number | yes |
| `derate` | number | yes |
| `no_edge` | boolean | yes |

### BrokerConnectIn

| Field | Type | Required |
|---|---|---|
| `provider` | string | yes |
| `credentials` | string | yes |

### CalibrationComparisonModel

| Field | Type | Required |
|---|---|---|
| `baseline` | string | yes |
| `horizon` | integer | yes |
| `window` | integer | yes |
| `n` | integer | yes |
| `sessions` | integer | yes |
| `belief_brier` | number | yes |
| `baseline_brier` | number | yes |
| `difference` | number | yes |
| `sessions_better` | integer | yes |

### CalibrationResponse

| Field | Type | Required |
|---|---|---|
| `resolved_forecasts` | integer | yes |
| `windows` | CalibrationWindowModel[] | yes |
| `comparisons` | CalibrationComparisonModel[] | no |

### CalibrationWindowModel

| Field | Type | Required |
|---|---|---|
| `model` | string | yes |
| `horizon` | integer | yes |
| `window` | integer | yes |
| `n` | integer | yes |
| `coverage_50` | number | yes |
| `coverage_80` | number | yes |
| `coverage_90` | number | yes |
| `mean_crps` | number | yes |
| `mean_brier` | number | yes |

### DailyCloseModel

| Field | Type | Required |
|---|---|---|
| `day` | string | yes |
| `close` | number | yes |

### DashboardResponse

| Field | Type | Required |
|---|---|---|
| `market_status` | string | yes |
| `quotes` | QuoteModel[] | yes |
| `seq` | integer | yes |

### DataStatusModel

| Field | Type | Required |
|---|---|---|
| `latest_session` | string/null | yes |
| `sessions_behind` | integer | yes |
| `stale` | boolean | yes |
| `last_run_date` | string/null | no |
| `last_run_finished_at` | string/null | no |

### DeleteIn

| Field | Type | Required |
|---|---|---|
| `confirm_name` | string | yes |

### DisagreementModel

| Field | Type | Required |
|---|---|---|
| `symbol` | string | yes |
| `as_of` | string | yes |
| `positive` | string[] | yes |
| `negative` | string[] | yes |

### EmailLoginRequest

| Field | Type | Required |
|---|---|---|
| `email` | string | yes |
| `password` | string | yes |
| `tenant_id` | string/null | no |

### EnabledIn

| Field | Type | Required |
|---|---|---|
| `enabled` | boolean | yes |

### EvidenceModel

| Field | Type | Required |
|---|---|---|
| `evidence_key` | string | yes |
| `source` | string | yes |
| `cluster_id` | string | yes |
| `valid_date` | string | yes |
| `half_life_sessions` | number | yes |
| `known_time` | string/null | no |
| `n_obs` | integer/null | no |
| `label` | string | no |

### ForecastModel

| Field | Type | Required |
|---|---|---|
| `forecast_id` | string | yes |
| `model` | string | yes |
| `horizon` | integer | yes |
| `issue_date` | string | yes |
| `maturity_date` | string | yes |
| `issue_close` | number | yes |
| `price_quantiles` | object | yes |
| `scenario_probs` | object | yes |

### HTTPValidationError

| Field | Type | Required |
|---|---|---|
| `detail` | ValidationError[] | no |

### LoginRequest

| Field | Type | Required |
|---|---|---|
| `password` | string | yes |

### LoginResponse

| Field | Type | Required |
|---|---|---|
| `token` | string | yes |

### MarketRegimeModel

| Field | Type | Required |
|---|---|---|
| `label` | string | yes |
| `probability` | number | yes |
| `as_of` | string | yes |
| `annualised_vol` | number | yes |

### MeResponse

| Field | Type | Required |
|---|---|---|
| `user_id` | string | yes |
| `tenant_id` | string | yes |
| `role` | string | yes |

### MemberRequest

| Field | Type | Required |
|---|---|---|
| `email` | string | yes |
| `role` | string | yes |

### MembershipOut

| Field | Type | Required |
|---|---|---|
| `tenant_id` | string | yes |
| `name` | string | yes |
| `role` | string | yes |
| `status` | string | yes |

### MessageIn

| Field | Type | Required |
|---|---|---|
| `content` | string | yes |

### QuoteModel

| Field | Type | Required |
|---|---|---|
| `symbol` | string | yes |
| `ltp` | number | yes |
| `change` | number | yes |
| `change_pct` | number | yes |
| `volume` | integer | yes |
| `realized_vol` | number/null | no |
| `volume_z_score` | number/null | no |
| `belief` | BeliefSummaryModel/null | no |
| `price_source` | string | no |
| `price_as_of` | string/null | no |

### RefreshRequest

| Field | Type | Required |
|---|---|---|
| `refresh_token` | string | yes |

### RegisterRequest

| Field | Type | Required |
|---|---|---|
| `email` | string | yes |
| `password` | string | yes |
| `workspace_name` | string/null | no |

### RegisterResponse

| Field | Type | Required |
|---|---|---|
| `access_token` | string | yes |
| `refresh_token` | string | yes |
| `expires_in` | integer | yes |
| `tenant_id` | string | yes |
| `role` | string | yes |
| `user_id` | string | yes |

### ReliabilityBinModel

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `scenario` | string | yes |
| `lower` | number | yes |
| `n` | integer | yes |
| `predicted` | number | yes |
| `observed` | number | yes |

### ReliabilityItem

| Field | Type | Required |
|---|---|---|
| `source` | string | yes |
| `horizon` | integer | yes |
| `weight` | number | yes |
| `n_resolved` | integer | yes |

### ReliabilityResponse

| Field | Type | Required |
|---|---|---|
| `as_of` | string/null | yes |
| `sources` | ReliabilityItem[] | yes |
| `tempering` | TemperingItem[] | yes |

### RoleRequest

| Field | Type | Required |
|---|---|---|
| `role` | string | yes |

### RuleIn

| Field | Type | Required |
|---|---|---|
| `rule_id` | string | yes |
| `expression` | string | yes |
| `severity` | string | no |
| `cooldown_hours` | number | no |
| `scope` | string | no |

### RuleUpdate

| Field | Type | Required |
|---|---|---|
| `expression` | string | yes |
| `severity` | string | no |
| `cooldown_hours` | number | no |
| `scope` | string | no |

### ScreenerItem

| Field | Type | Required |
|---|---|---|
| `symbol` | string | yes |
| `horizon` | integer | yes |
| `score` | number | yes |
| `probabilities` | object | yes |
| `no_edge` | boolean | yes |
| `reasons` | string[] | yes |
| `shift` | number | no |

### ScreenerResponse

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `rerate` | ScreenerItem[] | yes |
| `derate` | ScreenerItem[] | yes |
| `no_edge` | integer | yes |
| `items` | ScreenerItem[] | no |

### SessionCreated

| Field | Type | Required |
|---|---|---|
| `session_id` | string | yes |

### SourceRefModel

| Field | Type | Required |
|---|---|---|
| `kind` | string | yes |
| `ref_id` | string | yes |
| `value` | string | yes |
| `url` | string/null | no |

### StockPageResponse

| Field | Type | Required |
|---|---|---|
| `symbol` | string | yes |
| `quote` | QuoteModel | yes |
| `bars_1m` | BarModel[] | yes |
| `daily_closes` | DailyCloseModel[] | no |
| `forecasts` | ForecastModel[] | no |
| `beliefs` | BeliefModel[] | no |

### SupportApproveIn

| Field | Type | Required |
|---|---|---|
| `minutes` | integer | no |

### SystemStatusResponse

| Field | Type | Required |
|---|---|---|
| `feed_status` | string | yes |
| `market_session` | string | yes |
| `source_health` | object | yes |
| `regime` | MarketRegimeModel/null | no |
| `data` | DataStatusModel/null | no |

### TemperingItem

| Field | Type | Required |
|---|---|---|
| `horizon` | integer | yes |
| `tau` | number | yes |
| `n_resolved` | integer | yes |

### TokenResponse

| Field | Type | Required |
|---|---|---|
| `access_token` | string | yes |
| `refresh_token` | string | yes |
| `expires_in` | integer | yes |
| `tenant_id` | string | yes |
| `role` | string | yes |

### TrackRecordResponse

| Field | Type | Required |
|---|---|---|
| `trust` | TrustPoint[] | yes |
| `bins` | ReliabilityBinModel[] | yes |

### TrustPoint

| Field | Type | Required |
|---|---|---|
| `as_of` | string | yes |
| `source` | string | yes |
| `horizon` | integer | yes |
| `weight` | number | yes |
| `n_resolved` | integer | yes |

### ValidationError

| Field | Type | Required |
|---|---|---|
| `loc` | [] | yes |
| `msg` | string | yes |
| `type` | string | yes |
| `input` | any | no |
| `ctx` | object | no |

### WatchlistResponse

| Field | Type | Required |
|---|---|---|
| `symbols` | string[] | yes |

### WatchlistUpdateRequest

| Field | Type | Required |
|---|---|---|
| `symbols` | string[] | yes |

### WorkspaceRequest

| Field | Type | Required |
|---|---|---|
| `name` | string | yes |
