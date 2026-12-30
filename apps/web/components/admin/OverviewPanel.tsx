import { formatBytes } from "@/lib/api";
import type { Overview } from "@/lib/admin-types";
import { BreakdownList, dateFormat, dateTimeFormat, label } from "./shared";

function queueAge(seconds: number): string {
  if (!seconds) return "Empty";
  if (seconds < 3600) return `${Math.max(1, Math.floor(seconds / 60))} min`;
  return `${(seconds / 3600).toFixed(1)} hr`;
}

export function OverviewPanel({ overview, onPeriod, onFailures }: {
  overview: Overview;
  onPeriod: (days: number) => void;
  onFailures: () => void;
}) {
  const { stats } = overview;
  const periodCredits = overview.usage.reduce((total, day) => total + day.credits, 0);
  const maximum = Math.max(1, ...overview.usage.map((day) => day.succeeded + day.failed));
  const labelEvery = overview.days === 90 ? 15 : overview.days === 30 ? 5 : 1;
  return (
    <div role="tabpanel" id="overview-panel" aria-labelledby="overview-tab">
      <dl className="dash-metrics">
        <div><dt>Accounts</dt><dd>{stats.total_users.toLocaleString()}</dd><dd className="metric-note">{stats.verified_users} verified · {stats.suspended_users} suspended</dd></div>
        <div><dt>Success rate</dt><dd>{stats.success_rate}%</dd><dd className="metric-note">{stats.period_succeeded} succeeded · {stats.period_failed} failed</dd></div>
        <div><dt>Period credits</dt><dd>{periodCredits.toLocaleString()}</dd><dd className="metric-note">{stats.period_credits_released} released · {stats.period_credits_adjusted >= 0 ? "+" : ""}{stats.period_credits_adjusted} adjusted</dd></div>
        <div><dt>Active jobs</dt><dd>{stats.active_jobs.toLocaleString()}</dd><dd className="metric-note">{stats.queue_depth} queued · oldest {queueAge(stats.oldest_queued_seconds)}</dd></div>
        <div><dt>Stored output</dt><dd>{formatBytes(stats.stored_bytes)}</dd><dd className="metric-note">{stats.stored_files} retained files</dd></div>
        <div>
          <dt>{stats.disk_scope === "storage" ? "Storage disk free" : "Scratch disk free"}</dt>
          <dd>{stats.disk_free_bytes === null ? "Unavailable" : formatBytes(stats.disk_free_bytes)}</dd>
          <dd className="metric-note">
            {stats.disk_used_bytes !== null && stats.disk_total_bytes !== null
              ? `${formatBytes(stats.disk_used_bytes)} used of ${formatBytes(stats.disk_total_bytes)}`
              : "Filesystem capacity is not available"}
          </dd>
        </div>
      </dl>

      <section className="usage-panel usage-panel-expanded" aria-labelledby="usage-heading">
        <div className="dash-panel-heading">
          <div><h2 id="usage-heading">Download activity</h2><p>{stats.period_jobs} jobs from {stats.period_active_users} active accounts in the last {overview.days} days.</p></div>
          <div className="period-control" role="group" aria-label="Statistics period">
            {[7, 30, 90].map((days) => <button key={days} type="button" aria-pressed={overview.days === days} onClick={() => onPeriod(days)}>{days} days</button>)}
          </div>
        </div>
        <div className="usage-legend"><span><i className="success" />Succeeded</span><span><i className="failed" />Failed</span><span>{stats.period_cancelled} cancelled in period</span></div>
        <div className="usage-chart-scroll" tabIndex={0} role="region" aria-label={`${overview.days}-day download chart`}>
          <ol
            className="usage-chart"
            style={{ gridTemplateColumns: `repeat(${overview.days}, minmax(0, 1fr))`, minWidth: overview.days === 90 ? 1200 : overview.days === 30 ? 720 : 0 }}
          >
            {overview.usage.map((day, index) => {
              const date = new Date(`${day.date}T00:00:00Z`);
              return (
                <li key={day.date} aria-label={`${dateFormat.format(date)}: ${day.jobs} jobs, ${day.succeeded} succeeded, ${day.failed} failed, ${day.credits} credits used, ${day.released} released`}>
                  <span className="usage-value" aria-hidden="true">{day.jobs}</span>
                  <div className="usage-track" aria-hidden="true">
                    <span className="usage-success" style={{ height: `${day.succeeded / maximum * 100}%` }} />
                    <span className="usage-failed" style={{ height: `${day.failed / maximum * 100}%` }} />
                  </div>
                  <time dateTime={day.date}>{index % labelEvery === 0 || index === overview.usage.length - 1 ? dateFormat.format(date) : ""}</time>
                  <small>{overview.days === 7 ? `${day.credits} cr` : ""}</small>
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      <div className="breakdown-grid">
        <BreakdownList title="Platforms" items={overview.platforms} />
        <BreakdownList title="Formats" items={overview.modes} />
        <BreakdownList title="Job states" items={overview.statuses} />
      </div>

      <div className="operations-grid">
        <section className="stack-panel" aria-labelledby="stack-heading">
          <div className="dash-panel-heading"><div><h2 id="stack-heading">Stack health</h2><p>Live application checks.</p></div></div>
          <ul className="service-list">
            {overview.services.map((item) => (
              <li key={item.name}>
                <span className={`service-dot ${item.status}`} aria-hidden="true" />
                <div><strong>{item.name}</strong><span>{item.detail}</span></div>
                <em>{item.status === "healthy" ? "Healthy" : item.status === "degraded" ? "Attention" : "Down"}</em>
              </li>
            ))}
          </ul>
        </section>
        <section className="failure-panel" aria-labelledby="failure-heading">
          <div className="dash-panel-heading">
            <div><h2 id="failure-heading">Recent failures</h2><p>Latest jobs needing review.</p></div>
            {overview.recent_failures.length > 0 && <button type="button" className="panel-link" onClick={onFailures}>View all</button>}
          </div>
          {overview.recent_failures.length === 0 ? <p className="dash-empty">No failed jobs recorded.</p> : (
            <ul className="compact-job-list">
              {overview.recent_failures.map((job) => <li key={job.id}><div><strong>{job.title}</strong><span>{job.user_email} · {label(job.platform)}</span></div><em>{label(job.error_code || "failed")}</em></li>)}
            </ul>
          )}
        </section>
      </div>

      <section className="recent-activity" aria-labelledby="recent-activity-heading">
        <div className="dash-panel-heading"><div><h2 id="recent-activity-heading">Recent admin activity</h2><p>Latest audited operations changes.</p></div></div>
        {overview.recent_activity.length === 0 ? <p className="dash-empty">No administrator actions recorded yet.</p> : (
          <ol className="activity-list">
            {overview.recent_activity.map((entry) => (
              <li key={entry.id}><span className="activity-action">{label(entry.action)}</span><div><strong>{entry.reason}</strong><span>{entry.actor_email || "Deleted administrator"} {entry.target_email ? `for ${entry.target_email}` : ""}</span></div><time dateTime={entry.created_at}>{dateTimeFormat.format(new Date(entry.created_at))}</time></li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
