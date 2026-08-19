/**
 * Vercel serverless function (Node.js runtime, Web Standard `fetch` export —
 * zero-config: no `@vercel/node` dependency, no `vercel.json` function entry
 * needed; Vercel auto-detects any file under /api exporting `fetch`/HTTP
 * method handlers). Runs alongside, NOT instead of, the existing Modal/
 * LightRAG corpus search (see src/lib/api.ts's `searchCorpus`): that service
 * has real, unavoidable cold-start latency (5-90s idle), so the Corpus page
 * fires this in parallel to get fast live web results on screen almost
 * immediately while the slow corpus search is still running.
 *
 * IMPORTANT — these are live, un-curated web results. They are NOT part of
 * the tracked 14-document corpus (which has its own separate, currently-
 * empty "web" signal_source — see modal_corpus.py's `_infer_source`) and
 * NOT part of the causal analysis. Keep that distinction visible in the UI;
 * do not merge this into the corpus's own facet taxonomy.
 *
 * Tavily API reference (fetched live during implementation):
 * https://docs.tavily.com/documentation/api-reference/endpoint/search
 *   Auth:    Authorization: Bearer <TAVILY_API_KEY>
 *   Request: POST https://api.tavily.com/search
 *            { query: string, search_depth?: "basic"|"advanced"|"fast"|"ultra-fast",
 *              max_results?: number (0-20), ... }
 *   Response: { query, answer?, images[], results: [{ title, url, content,
 *              score, raw_content?, favicon?, images?, id }], response_time,
 *              usage?, request_id }
 *   Note: `published_date` is not part of the documented general-topic
 *   response shape, but is read defensively below in case Tavily includes
 *   it (it does for topic="news" and has been observed ad hoc elsewhere).
 */

interface TavilySearchResult {
  title?: string;
  url?: string;
  content?: string;
  score?: number;
  published_date?: string;
}

interface TavilySearchResponse {
  query?: string;
  results?: TavilySearchResult[];
}

interface WebSearchRequestBody {
  query?: string;
  launchEvent?: string | null;
}

const TAVILY_URL = 'https://api.tavily.com/search';
const TAVILY_TIMEOUT_MS = 12_000;

function jsonError(status: number, message: string): Response {
  return Response.json({ error: message }, { status });
}

async function handle(request: Request): Promise<Response> {
  if (request.method !== 'POST') {
    return jsonError(405, 'Method not allowed — use POST');
  }

  // Fail closed with a structured, honest error — never an unhandled throw
  // or a fake 200. The frontend (src/lib/api.ts's searchWeb) treats a
  // thrown/rejected call as "unreachable"; this path is instead a clean,
  // renderable "not configured" state (mirrors MODAL_CONFIGURED/
  // API_CONFIGURED in src/lib/api.ts).
  const apiKey = process.env.TAVILY_API_KEY;
  if (!apiKey) {
    return jsonError(503, 'Web search not configured (TAVILY_API_KEY missing)');
  }

  let body: WebSearchRequestBody;
  try {
    body = await request.json();
  } catch {
    return jsonError(400, 'Invalid JSON request body');
  }

  const query = (typeof body.query === 'string' ? body.query : '').trim();
  if (!query) {
    return jsonError(400, 'Missing required "query" field');
  }

  // launch_event is a plain keyword concept that transfers well to a
  // generic web search, so it's folded into the query text (the frontend
  // resolves the slug to its human-readable label, e.g. "GPT-5", before
  // sending it here — see FilterSidebar's LAUNCH_EVENTS). signal_source,
  // time_window and sentiment do NOT transfer to live web results and are
  // intentionally never sent to this endpoint — see Corpus.tsx.
  const finalQuery = body.launchEvent ? `${query} ${body.launchEvent}` : query;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TAVILY_TIMEOUT_MS);

  let tavilyRes: Response;
  try {
    tavilyRes = await fetch(TAVILY_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        query: finalQuery,
        search_depth: 'basic',
        max_results: 5,
      }),
      signal: controller.signal,
    });
  } catch (e: any) {
    const msg =
      e?.name === 'AbortError'
        ? `Tavily request timed out after ${TAVILY_TIMEOUT_MS / 1000}s`
        : `Tavily request failed: ${e?.message ?? String(e)}`;
    return jsonError(502, msg);
  } finally {
    clearTimeout(timer);
  }

  if (!tavilyRes.ok) {
    let detail = tavilyRes.statusText;
    try {
      const errBody: any = await tavilyRes.json();
      detail = errBody?.detail ?? errBody?.error ?? JSON.stringify(errBody);
    } catch {
      // non-JSON error body from Tavily — keep statusText fallback above
    }
    return jsonError(502, `Tavily search failed (${tavilyRes.status}): ${detail}`);
  }

  let data: TavilySearchResponse;
  try {
    data = await tavilyRes.json();
  } catch {
    return jsonError(502, 'Tavily returned a non-JSON response');
  }

  const results = (data.results ?? []).map((r) => ({
    title: r.title ?? '',
    url: r.url ?? '',
    content: r.content ?? '',
    score: typeof r.score === 'number' ? r.score : 0,
    publishedDate: r.published_date ?? null,
  }));

  return Response.json({ query: finalQuery, results }, { status: 200 });
}

export default {
  async fetch(request: Request): Promise<Response> {
    // Top-level safety net — guarantees this endpoint can never bubble an
    // unhandled exception into a bare 500 HTML error page; every path
    // returns a structured JSON body the frontend can render as an honest
    // status message.
    try {
      return await handle(request);
    } catch (e: any) {
      return jsonError(500, `Unexpected error in web search: ${e?.message ?? String(e)}`);
    }
  },
};
