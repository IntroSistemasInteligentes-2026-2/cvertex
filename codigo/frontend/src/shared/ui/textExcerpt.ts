export function textExcerpt(text: string, limit = 230) {
  const characters = Array.from(text);
  if (characters.length <= limit) return text;
  const start = characters.slice(0, limit).join('');
  const boundary = start.search(/\s+\S*$/u);
  return (boundary > limit * 0.7 ? start.slice(0, boundary) : start).trimEnd() + '…';
}
