// Parser of the SSE body of POST /api/chat (LAB-97). Pure function: k6 hands over the whole body once the stream ends.
// Events of chat-service: sources, token, done {fragments, turnId}, error {code, message}.

export function parseSseResponse(body) {
  const result = {
    hasSources: false,
    tokenEvents: 0,
    hasDone: false,
    doneFragments: null,
    turnId: null,
    hasError: false,
    errorCode: null,
    errorMessage: null,
  };
  if (typeof body !== 'string') {
    return result;
  }
  for (const block of body.split(/\r?\n\r?\n/)) {
    let name = null;
    const data = [];
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        name = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        data.push(line.slice(5).replace(/^ /, ''));
      }
    }
    if (name === 'token') {
      result.tokenEvents += 1;
    } else if (name === 'sources') {
      result.hasSources = true;
    } else if (name === 'done') {
      const payload = parseData(data);
      result.hasDone = true;
      result.doneFragments = payload.fragments === undefined ? null : payload.fragments;
      result.turnId = payload.turnId === undefined ? null : payload.turnId;
    } else if (name === 'error') {
      const payload = parseData(data);
      result.hasError = true;
      result.errorCode = payload.code || null;
      result.errorMessage = payload.message || null;
    }
  }
  return result;
}

function parseData(lines) {
  try {
    return JSON.parse(lines.join('\n')) || {};
  } catch (e) {
    return {};
  }
}
