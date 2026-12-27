export const DATABASE_STORAGE = 'database';

export function validBillboardCatalogPage(result, request) {
  if (
    !result ||
    !Array.isArray(result.items) ||
    !Number.isSafeInteger(result.total) ||
    result.total < 0 ||
    !Number.isSafeInteger(result.offset) ||
    result.offset !== request.offset ||
    !Number.isSafeInteger(result.limit) ||
    result.limit !== request.limit ||
    result.limit < 1 ||
    result.items.length > result.limit
  )
    return false;
  const next = result.offset + result.limit < result.total ? result.offset + result.limit : null;
  if (
    result.next_offset !== next ||
    result.items.length !== Math.min(result.limit, Math.max(0, result.total - result.offset))
  )
    return false;
  const ids = new Set();
  return result.items.every((item) => {
    if (
      !item ||
      typeof item.id !== 'string' ||
      !item.id ||
      ids.has(item.id) ||
      typeof item.name !== 'string' ||
      typeof item.category !== 'string' ||
      !item.modeling ||
      typeof item.modeling !== 'object' ||
      Array.isArray(item.modeling) ||
      !Array.isArray(item.maps)
    )
      return false;
    ids.add(item.id);
    if (
      ['purpose', 'composition'].some(
        (key) => item.modeling[key] != null && typeof item.modeling[key] !== 'string',
      )
    )
      return false;
    return item.maps.every(
      (map) =>
        map &&
        typeof map.map === 'string' &&
        typeof map.source_path === 'string' &&
        (map.occurrences == null || (Number.isSafeInteger(map.occurrences) && map.occurrences >= 0)),
    );
  });
}

export function billboardCategoryLabel(categories, category) {
  return Object.hasOwn(categories, category) ? categories[category] : '분류 확인 불가';
}

// 서버는 요청당 최대 30종이다. 48개 보기는 같은 원본의 두 구간을 모두 검증한 후 표시한다.
export async function readBillboardPage(request, fetchPage) {
  const part = { ...request, limit: Math.min(request.limit, 24) };
  const first = await fetchPage(part);
  const invalid = '빌보드 목록 응답 형식을 확인할 수 없습니다.';
  if (!validBillboardCatalogPage(first, part)) throw new Error(invalid);
  if (request.limit === part.limit) return first;
  let result = { ...first, limit: request.limit };
  if (first.next_offset != null) {
    const next = { ...part, offset: first.next_offset };
    const second = await fetchPage(next);
    if (!validBillboardCatalogPage(second, next)) throw new Error(invalid);
    if (
      first.total !== second.total ||
      first.storage !== second.storage ||
      first.revision !== second.revision
    )
      throw new Error('조회 중 빌보드 목록이 변경됐습니다. 다시 검색하세요.');
    result = { ...result, items: [...first.items, ...second.items], next_offset: second.next_offset };
  }
  if (!validBillboardCatalogPage(result, request)) throw new Error(invalid);
  return result;
}
