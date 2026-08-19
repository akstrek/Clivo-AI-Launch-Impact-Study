import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import handler from './web-search';

const ENDPOINT = 'http://localhost/api/web-search';

function postRequest(body: unknown, init: RequestInit = {}): Request {
  return new Request(ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: typeof body === 'string' ? body : JSON.stringify(body),
    ...init,
  });
}

function rawPostRequest(rawBody: string): Request {
  return new Request(ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: rawBody,
  });
}

let originalApiKey: string | undefined;

beforeEach(() => {
  originalApiKey = process.env.TAVILY_API_KEY;
  process.env.TAVILY_API_KEY = 'test-key';
  vi.stubGlobal('fetch', vi.fn());
});

afterEach(() => {
  if (originalApiKey === undefined) {
    delete process.env.TAVILY_API_KEY;
  } else {
    process.env.TAVILY_API_KEY = originalApiKey;
  }
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function mockTavilyOk(json: unknown) {
  (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
    ok: true,
    status: 200,
    statusText: 'OK',
    json: async () => json,
  } as unknown as Response);
}

describe('web-search handler — method guard', () => {
  it('returns 405 JSON error for non-POST requests', async () => {
    const req = new Request(ENDPOINT, { method: 'GET' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(405);
    const body = await res.json();
    expect(body).toHaveProperty('error');
    expect(body.error).toMatch(/method not allowed/i);
  });
});

describe('web-search handler — configuration guard', () => {
  it('returns 503 JSON error (fails closed) when TAVILY_API_KEY is unset', async () => {
    delete process.env.TAVILY_API_KEY;
    const req = postRequest({ query: 'GPT-5 launch' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body).toHaveProperty('error');
    expect(body.error).toMatch(/not configured/i);
    // Must never reach Tavily when unconfigured.
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe('web-search handler — request body validation', () => {
  it('returns 400 for invalid JSON request body', async () => {
    const req = rawPostRequest('{not valid json');
    const res = await handler.fetch(req);
    expect(res.status).toBe(400);
    const body = await res.json();
    expect(body.error).toMatch(/invalid json/i);
  });

  it('returns 400 when the query field is missing', async () => {
    const req = postRequest({});
    const res = await handler.fetch(req);
    expect(res.status).toBe(400);
    const body = await res.json();
    expect(body.error).toMatch(/missing required "query"/i);
  });

  it('returns 400 when the query field is an empty string', async () => {
    const req = postRequest({ query: '   ' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(400);
    const body = await res.json();
    expect(body.error).toMatch(/missing required "query"/i);
  });
});

describe('web-search handler — query composition', () => {
  it('appends launchEvent to the query text sent to Tavily', async () => {
    mockTavilyOk({ query: 'ignored', results: [] });
    const req = postRequest({ query: 'funding news', launchEvent: 'GPT-5' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(200);

    const [, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    const sentBody = JSON.parse(init.body as string);
    expect(sentBody.query).toBe('funding news GPT-5');

    const body = await res.json();
    expect(body.query).toBe('funding news GPT-5');
  });

  it('sends the query as-is when launchEvent is absent', async () => {
    mockTavilyOk({ results: [] });
    const req = postRequest({ query: 'funding news' });
    await handler.fetch(req);

    const [, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    const sentBody = JSON.parse(init.body as string);
    expect(sentBody.query).toBe('funding news');
  });

  it('sends the query as-is when launchEvent is null', async () => {
    mockTavilyOk({ results: [] });
    const req = postRequest({ query: 'funding news', launchEvent: null });
    await handler.fetch(req);

    const [, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    const sentBody = JSON.parse(init.body as string);
    expect(sentBody.query).toBe('funding news');
  });
});

describe('web-search handler — upstream fetch failure', () => {
  it('returns 502 with the underlying message when the Tavily fetch throws a network error', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(new Error('getaddrinfo ENOTFOUND api.tavily.com'));
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toMatch(/tavily request failed/i);
    expect(body.error).toMatch(/getaddrinfo ENOTFOUND/);
  });

  it('returns 502 with a timeout-specific message when the Tavily fetch aborts', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(
      new DOMException('The operation was aborted', 'AbortError')
    );
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toMatch(/timed out after 12s/i);
  });
});

describe('web-search handler — upstream non-ok response', () => {
  it('returns 502 with detail extracted from the "detail" field of a JSON error body', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 401,
      statusText: 'Unauthorized',
      json: async () => ({ detail: 'Invalid API key' }),
    } as unknown as Response);
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toContain('401');
    expect(body.error).toContain('Invalid API key');
  });

  it('returns 502 with detail extracted from the "error" field of a JSON error body', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 429,
      statusText: 'Too Many Requests',
      json: async () => ({ error: 'Rate limit exceeded' }),
    } as unknown as Response);
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toContain('429');
    expect(body.error).toContain('Rate limit exceeded');
  });

  it('falls back to statusText when the error body is not JSON-parseable', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 500,
      statusText: 'Internal Server Error',
      json: async () => {
        throw new Error('not json');
      },
    } as unknown as Response);
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toContain('500');
    expect(body.error).toContain('Internal Server Error');
  });
});

describe('web-search handler — upstream ok but non-JSON body', () => {
  it('returns 502 "non-JSON response" when Tavily responds 200 with a non-JSON body', async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      status: 200,
      statusText: 'OK',
      json: async () => {
        throw new Error('unexpected token');
      },
    } as unknown as Response);
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(502);
    const body = await res.json();
    expect(body.error).toMatch(/non-json response/i);
  });
});

describe('web-search handler — success mapping', () => {
  it('maps a valid Tavily response to { query, results } with all fields populated', async () => {
    mockTavilyOk({
      query: 'irrelevant, finalQuery from request is used instead',
      results: [
        {
          title: 'Article A',
          url: 'https://example.com/a',
          content: 'Some content',
          score: 0.87,
          published_date: '2026-01-01',
        },
      ],
    });
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.query).toBe('foo');
    expect(body.results).toEqual([
      {
        title: 'Article A',
        url: 'https://example.com/a',
        content: 'Some content',
        score: 0.87,
        publishedDate: '2026-01-01',
      },
    ]);
  });

  it('defaults missing title/url/content to empty strings, missing/non-number score to 0, and missing published_date to null', async () => {
    mockTavilyOk({
      results: [{}],
    });
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.results).toEqual([
      { title: '', url: '', content: '', score: 0, publishedDate: null },
    ]);
  });

  it('defaults a non-number score to 0', async () => {
    mockTavilyOk({
      results: [{ title: 'X', score: 'not-a-number' }],
    });
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    const body = await res.json();
    expect(body.results[0].score).toBe(0);
  });

  it('returns an empty results array when Tavily omits results entirely', async () => {
    mockTavilyOk({ query: 'foo' });
    const req = postRequest({ query: 'foo' });
    const res = await handler.fetch(req);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.results).toEqual([]);
  });
});

describe('web-search handler — outer safety net', () => {
  it('catches an unexpected thrown error anywhere in handle() and returns 500 JSON, never an unhandled exception', async () => {
    // Tavily responds 200 with a JSON body whose `results` field is not an
    // array (e.g. a malformed upstream payload). `data.results ?? []` still
    // evaluates to the truthy string, so `.map` throws a TypeError that is
    // NOT caught by the inner try/catch blocks in handle() — only the outer
    // fetch() wrapper's try/catch can catch it. This exercises that net.
    mockTavilyOk({ results: 'not-an-array' });
    const req = postRequest({ query: 'foo' });

    const res = await handler.fetch(req);
    expect(res).toBeInstanceOf(Response);
    expect(res.status).toBe(500);
    const body = await res.json();
    expect(body.error).toMatch(/unexpected error in web search/i);
  });
});
