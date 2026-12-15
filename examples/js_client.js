/**
 * JavaScript / Node.js / 浏览器调用示例。
 * 浏览器场景服务端默认允许 CORS；若设置 api_key，请用 header 传递。
 */
const ENV = typeof process !== "undefined" ? process.env : {};
const BASE = ENV.MIJIA_API_URL || "http://127.0.0.1:8787/api/v1";
const API_KEY = ENV.MIJIA_API_KEY || "";

async function call(method, path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(API_KEY ? { "X-API-Key": API_KEY } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const payload = await res.json();
  if (!res.ok || !payload.ok) throw new Error(JSON.stringify(payload.error || payload));
  return payload.data;
}

(async () => {
  const health = await call("GET", "/health");
  console.log("health:", health.status);

  const devices = await call("GET", "/devices");
  console.log("devices:", devices.map((d) => `${d.name}(${d.did})`).join(", "));

  if (devices.length) {
    const did = devices[0].did;
    const props = await call("GET", `/devices/${did}/properties`);
    console.log("properties:", props);

    // await call("PUT", `/devices/${did}/properties/on`, { value: true });
  }
})().catch((e) => console.error("调用失败:", e.message));
