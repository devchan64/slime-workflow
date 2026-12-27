import { activityAvailable, catalogOrder, comparisonState } from './modelCatalogIds.mjs';
import { validBackupJob } from './modelBackupResults.mjs';

export function validCatalogHistory(value) {
  return Boolean(
    value &&
      Array.isArray(value.records) &&
      value.records.every(
        (record) =>
          record &&
          typeof record === 'object' &&
          !Array.isArray(record) &&
          typeof record.job_id === 'string' &&
          ['model', 'operation', 'status', 'started_at'].every(
            (key) => record[key] == null || typeof record[key] === 'string',
          ),
      ),
  );
}
export function validCatalogVerification(value, jobId, model) {
  return Boolean(
    validBackupJob(value, jobId) &&
      value.model === model &&
      (value.target == null || typeof value.target === 'string'),
  );
}

export function validCatalogOverview(value) {
  const object = (item) => item !== null && typeof item === 'object' && !Array.isArray(item);
  const objects = (items) => Array.isArray(items) && items.every(object);
  const optionalObjects = (items) => items == null || objects(items);
  const optionalText = (item, keys) =>
    keys.every((key) => item[key] == null || typeof item[key] === 'string');
  const validPartial = (item) =>
    item == null ||
    (object(item) &&
      ((item.partial_files == null && item.partial_allocated_bytes == null) ||
        (Number.isSafeInteger(item.partial_files) &&
          item.partial_files >= 0 &&
          Number.isSafeInteger(item.partial_allocated_bytes) &&
          item.partial_allocated_bytes >= 0)));
  const validInstall = (install) =>
    install == null ||
    (object(install) &&
      optionalObjects(install.declared_sources) &&
      (install.declared_file_count == null || Number.isFinite(install.declared_file_count)));
  const validRestore = (record) =>
    record == null ||
    (object(record) &&
      typeof record.snapshot_id === 'string' &&
      typeof record.observed_at === 'string' &&
      (record.latest_snapshot_match == null || typeof record.latest_snapshot_match === 'boolean') &&
      ['files', 'timestamp_mismatches', 'partial_files'].every(
        (key) => Number.isSafeInteger(record[key]) && record[key] >= 0,
      ));
  if (
    !object(value) ||
    !objects(value.components) ||
    !objects(value.unclassified) ||
    !optionalObjects(value.unclassified_nested)
  )
    return false;
  if (
    !optionalText(value, ['note', 'backup_error']) ||
    value.unclassified.some((item) => typeof item.name !== 'string')
  )
    return false;
  if (
    value.storage_survey != null &&
    (!object(value.storage_survey) || !optionalText(value.storage_survey, ['finished_at']))
  )
    return false;
  if (
    value.duplicate_survey != null &&
    (!object(value.duplicate_survey) ||
      typeof value.duplicate_survey.observed_at !== 'string' ||
      !Number.isSafeInteger(value.duplicate_survey.error_count) ||
      value.duplicate_survey.error_count < 0 ||
      !objects(value.duplicate_survey.groups) ||
      value.duplicate_survey.groups.some(
        (group) =>
          !Number.isSafeInteger(group.size) ||
          group.size < 0 ||
          !objects(group.paths) ||
          (group.distinct_files != null &&
            (!Number.isSafeInteger(group.distinct_files) || group.distinct_files < 0)) ||
          (group.duplicate_logical_bytes != null &&
            (!Number.isSafeInteger(group.duplicate_logical_bytes) || group.duplicate_logical_bytes < 0)) ||
          group.paths.some(
            (path) =>
              typeof path.path !== 'string' ||
              !Object.values(comparisonState).includes(path.state) ||
              (path.services != null &&
                (!Array.isArray(path.services) ||
                  path.services.some((service) => typeof service !== 'string'))) ||
              !validRestore(path.restore_record),
          ),
      ))
  )
    return false;
  if (
    value.minimax_complete_observation != null &&
    (!object(value.minimax_complete_observation) ||
      typeof value.minimax_complete_observation.observed_at !== 'string' ||
      !objects(value.minimax_complete_observation.files) ||
      value.minimax_complete_observation.files.some(
        (item) =>
          typeof item.model !== 'string' ||
          typeof item.path !== 'string' ||
          typeof item.snapshot_id !== 'string' ||
          typeof item.matches_pinned !== 'boolean' ||
          typeof item.matches_recorded_snapshot_hash !== 'boolean',
      ))
  )
    return false;
  if (
    value.partial_prefix_survey != null &&
    (!object(value.partial_prefix_survey) ||
      value.partial_prefix_survey.version !== 1 ||
      typeof value.partial_prefix_survey.observed_at !== 'string' ||
      !objects(value.partial_prefix_survey.records) ||
      value.partial_prefix_survey.records.some(
        (item) =>
          typeof item.model !== 'string' ||
          typeof item.final_path !== 'string' ||
          !Object.values(comparisonState).includes(item.status) ||
          (item.current_identity != null &&
            !['matches', 'changed', 'unavailable'].includes(item.current_identity)) ||
          (item.partial_path != null && typeof item.partial_path !== 'string') ||
          ['prefix_bytes', 'final_bytes'].some(
            (key) => item[key] != null && (!Number.isSafeInteger(item[key]) || item[key] < 0),
          ),
      ))
  )
    return false;
  if (
    value.external_weight_survey != null &&
    (!object(value.external_weight_survey) ||
      typeof value.external_weight_survey.observed_at !== 'string' ||
      value.external_weight_survey.minimum_bytes_exclusive !== 100 * 1024 ** 2 ||
      !Number.isSafeInteger(value.external_weight_survey.error_count) ||
      value.external_weight_survey.error_count < 0 ||
      !objects(value.external_weight_survey.groups) ||
      value.external_weight_survey.groups.some(
        (group) =>
          typeof group.path !== 'string' ||
          !['files', 'logical_bytes', 'allocated_bytes', 'changed', 'error_count'].every(
            (key) => Number.isSafeInteger(group[key]) && group[key] >= 0,
          ),
      ))
  )
    return false;
  if (
    value.activity != null &&
    (!object(value.activity) ||
      (value.activity.queue != null &&
        (!object(value.activity.queue) || !optionalObjects(value.activity.queue.jobs))) ||
      (value.activity.reservations != null &&
        (!object(value.activity.reservations) || !optionalObjects(value.activity.reservations.records))))
  )
    return false;
  if (activityAvailable(value.activity?.queue) && !objects(value.activity.queue.jobs)) return false;
  if (activityAvailable(value.activity?.reservations) && !objects(value.activity.reservations.records))
    return false;
  if (
    value.unclassified_nested?.some(
      (item) =>
        typeof item.path !== 'string' ||
        !object(item.storage_observation) ||
        !Number.isFinite(item.storage_observation.files),
    )
  )
    return false;
  if (
    value.surveyed_model_roots != null &&
    (!Array.isArray(value.surveyed_model_roots) ||
      value.surveyed_model_roots.some((root) => typeof root !== 'string'))
  )
    return false;
  if (
    value.surveyed_model_children != null &&
    (!objects(value.surveyed_model_children) ||
      value.surveyed_model_children.some(
        (item) =>
          typeof item.path !== 'string' ||
          !object(item.storage_observation) ||
          !['allocated_bytes', 'files', 'links', 'errors'].every((key) =>
            Number.isFinite(item.storage_observation[key]),
          ) ||
          !validPartial(item.storage_observation),
      ))
  )
    return false;
  return value.components.every((component) => {
    const item = component.declaration;
    return (
      object(item) &&
      ['id', 'label', 'kind', 'path'].every((key) => typeof item[key] === 'string') &&
      optionalText(item, ['source', 'revision', 'usage_note']) &&
      Array.isArray(item.services) &&
      item.services.every((service) => typeof service === 'string') &&
      (component.license_status == null ||
        ['ready', 'missing', 'invalid', 'undeclared'].includes(component.license_status)) &&
      (item.license_download == null ||
        (object(item.license_download) &&
          Array.isArray(item.license_download.files) &&
          item.license_download.files.every((file) => object(file) && typeof file.path === 'string') &&
          (item.license_download.license == null || typeof item.license_download.license === 'string'))) &&
      (item.optional_services == null ||
        (Array.isArray(item.optional_services) &&
          item.optional_services.every((service) => typeof service === 'string'))) &&
      (component.alternate_installations === undefined || objects(component.alternate_installations)) &&
      optionalObjects(component.observed_links) &&
      (component.declared_version == null ||
        (object(component.declared_version) && optionalText(component.declared_version, ['id']))) &&
      validInstall(component.installation_metadata) &&
      validRestore(component.restore_record) &&
      validPartial(component.storage_observation) &&
      (component.alternate_installations || []).every(
        (alt) =>
          optionalText(alt, ['path', 'backup_target']) &&
          validInstall(alt.installation_metadata) &&
          validRestore(alt.restore_record) &&
          validPartial(alt.storage_observation),
      ) &&
      (component.observed_links || []).every((link) => optionalText(link, ['path', 'resolved']))
    );
  });
}

export function searchCatalog(components, query) {
  const terms = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return components.filter(
    ({ declaration: item, declared_version: version, alternate_installations: alternates }) => {
      const text = [
        item.id,
        item.label,
        item.kind,
        item.path,
        item.source || '',
        item.revision || '',
        item.usage_note || '',
        version?.id || '',
        ...(item.services || []),
        ...(alternates || []).map((alt) => alt.path),
      ]
        .join(' ')
        .toLocaleLowerCase();
      return terms.every((term) => text.includes(term));
    },
  );
}

export function withObservedPartialDownloads(components) {
  return components.filter(
    (component) =>
      component.storage_observation?.partial_files > 0 ||
      (component.alternate_installations || []).some(
        (install) => install.storage_observation?.partial_files > 0,
      ),
  );
}

export function partialDownloadCandidates(components) {
  const candidates = new Map();
  for (const component of components) {
    const item = component.declaration;
    const installs = [
      {
        path: item.path,
        backup_target: item.path.includes('/') ? null : item.path,
        ...component.presence,
        storage_observation: component.storage_observation,
        restore_record: component.restore_record,
      },
      ...(component.alternate_installations || []).filter(
        (install) => !install.retained_original && !install.external_cache,
      ),
    ];
    for (const install of installs) {
      if (!install.path || !(install.storage_observation?.partial_files > 0)) continue;
      const key = `${item.id}\0${install.path}`;
      const previous = candidates.get(key);
      if (!previous || install.backup_target === install.path)
        candidates.set(key, { declaration: item, ...install });
    }
  }
  return [...candidates.values()];
}

export function installationJobs(jobs, target) {
  if (!Array.isArray(jobs) || !target) return [];
  return jobs.filter((job) => job && job.model === target);
}

export function preferredCurrentInstallation(alternates) {
  const available = (alternates || []).filter(
    (install) => install.local_present === true && install.backup_target,
  );
  const first = available[0];
  if (!first) return undefined;
  return (
    available.find((install) => install.path === first.path && install.backup_target === first.path) || first
  );
}

export function relatedActivity(activity, services) {
  const names = new Set(services || []);
  const matches = (job) => names.has(job.source_service || job.service);
  return {
    queued: (activity?.queue?.jobs || []).filter(matches),
    reservations: (activity?.reservations?.records || []).filter(matches),
  };
}

export function sortCatalog(components, order) {
  if (order !== catalogOrder.allocated) return components;
  const size = (item) =>
    item.presence?.local_present === false
      ? item.alternate_installations?.find((alt) => alt.local_present && alt.storage_observation)
          ?.storage_observation?.allocated_bytes
      : item.storage_observation?.allocated_bytes;
  return [...components].sort((a, b) => {
    const av = size(a),
      bv = size(b);
    const aKnown = Number.isFinite(av),
      bKnown = Number.isFinite(bv);
    if (aKnown !== bKnown) return aKnown ? -1 : 1;
    return aKnown ? bv - av : 0;
  });
}

// Observations are grouped by installation root; no deletion safety is inferred.
export function cleanupCandidates(result) {
  const candidates = new Map();
  const ensure = (path, target = path) => {
    const key = `${path}\0${target || ''}`;
    if (!candidates.has(key))
      candidates.set(key, {
        path,
        target,
        reasons: [],
        services: new Set(),
        duplicates: [],
        partial: null,
        snapshot: null,
        restore: null,
      });
    return candidates.get(key);
  };
  for (const partial of partialDownloadCandidates(result.components)) {
    const row = ensure(partial.path, partial.backup_target);
    row.reasons.push('미완료 확장자');
    row.partial = partial.storage_observation;
    row.snapshot = partial.snapshot_present ?? null;
    row.restore = partial.restore_record ?? null;
    for (const service of partial.declaration.services) row.services.add(service);
  }
  for (const group of result.duplicate_survey?.groups || []) {
    for (const entry of group.paths) {
      const root = entry.path.split('/')[0];
      const row = ensure(root);
      if (!row.reasons.includes('동일 내용 조사')) row.reasons.push('동일 내용 조사');
      row.duplicates.push({ path: entry.path, state: entry.state, via_link: entry.via_link === true });
      row.snapshot = entry.snapshot_present ?? row.snapshot;
      row.restore = entry.restore_record ?? row.restore;
      for (const service of entry.services || []) row.services.add(service);
    }
  }
  for (const component of result.components) {
    const item = component.declaration;
    const alternates = component.alternate_installations || [];
    const current =
      component.presence?.local_present === true && !item.path.includes('/')
        ? {
            ...component.presence,
            path: item.path,
            backup_target: item.path,
            restore_record: component.restore_record,
          }
        : preferredCurrentInstallation(alternates);
    for (const original of alternates.filter((alt) => alt.retained_original && alt.path)) {
      const row = ensure(original.path, current?.backup_target || null);
      row.reasons.push('이관 후 보존 원본');
      row.observation = original.storage_observation || null;
      row.snapshot = current?.snapshot_present ?? null;
      row.restore = current?.restore_record ?? null;
      row.current = current?.path || null;
      for (const service of item.services) row.services.add(service);
    }
  }
  return [...candidates.values()].map((row) => ({ ...row, services: [...row.services].sort() }));
}

export function duplicateObservationCounts(entries) {
  return entries.reduce(
    (counts, entry) => {
      if (Object.hasOwn(counts, entry.state)) counts[entry.state]++;
      return counts;
    },
    { matches: 0, different: 0, unavailable: 0 },
  );
}
