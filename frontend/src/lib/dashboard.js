export function visualLabel(record) {
  if (record.status === 'failed') return 'Failed';
  if (record.status === 'insufficient_evidence') return 'Insufficient';
  return record.visual?.verdict || 'Unavailable';
}

export function audioLabel(record) {
  if (record.audio?.status === 'complete') return record.audio.verdict || 'Unavailable';
  if (record.audio?.status === 'insufficient_evidence') return 'Insufficient';
  return 'Unavailable';
}

export function sessionMetrics(records) {
  const counts = { total: records.length, real: 0, fake: 0, review: 0, audio: 0, disagreements: 0 };
  for (const record of records) {
    const visual = visualLabel(record);
    if (visual === 'REAL') counts.real += 1;
    else if (visual === 'FAKE') counts.fake += 1;
    else counts.review += 1;
    if (record.audio?.status === 'complete') {
      counts.audio += 1;
      if (['REAL', 'FAKE'].includes(visual) && record.audio.verdict !== visual) counts.disagreements += 1;
    }
  }
  return counts;
}

export function filterSessionRecords(records, { query = '', finding = 'all', sort = 'newest' } = {}) {
  const needle = query.trim().toLocaleLowerCase();
  const filtered = records.filter((record) => {
    if (finding !== 'all' && visualLabel(record).toLowerCase() !== finding) return false;
    return !needle || [record.source?.name, record.id, record.batch_id, record.visual?.verdict, record.audio?.verdict]
      .some((value) => String(value || '').toLocaleLowerCase().includes(needle));
  });
  return filtered.sort((a, b) => {
    if (sort === 'name') return String(a.source?.name || '').localeCompare(String(b.source?.name || ''));
    if (sort === 'score') return (b.visual?.score ?? -1) - (a.visual?.score ?? -1);
    return Date.parse(b.created_at) - Date.parse(a.created_at);
  });
}

export function batchSummaries(records) {
  const groups = new Map();
  for (const record of records) {
    if (!record.batch_id) continue;
    const group = groups.get(record.batch_id) || { id: record.batch_id, records: [], created_at: record.created_at };
    group.records.push(record);
    if (Date.parse(record.created_at) > Date.parse(group.created_at)) group.created_at = record.created_at;
    groups.set(record.batch_id, group);
  }
  return [...groups.values()]
    .map((group) => ({ ...group, metrics: sessionMetrics(group.records) }))
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

export function recentActivity(records, days = 7, now = new Date()) {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Array.from({ length: days }, (_, index) => {
    const day = new Date(today);
    day.setDate(today.getDate() - (days - 1 - index));
    const next = new Date(day);
    next.setDate(day.getDate() + 1);
    const items = records.filter((record) => {
      const time = Date.parse(record.created_at);
      return time >= day.getTime() && time < next.getTime();
    });
    return { date: day, total: items.length, fake: items.filter((item) => visualLabel(item) === 'FAKE').length };
  });
}
