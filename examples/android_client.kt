// Android 其他 App 调用示例（OkHttp + Kotlin）
// implementation("com.squareup.okhttp3:okhttp:4.12.0")
//
// 真机上运行 MijiaApiApp 时，BASE 使用 http://127.0.0.1:8787；
// 同一 WiFi 的另一台设备访问时使用 http://<运行服务的手机IP>:8787。
// Android 9+ 默认禁止明文 HTTP，需在 AndroidManifest 设置
// android:usesCleartextTraffic="true" 或配置 network_security_config。

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

private const val BASE = "http://127.0.0.1:8787/api/v1"
private const val API_KEY = "" // 如服务端开启鉴权则填写

class MijiaClient {
    private val client = OkHttpClient()
    private val json = "application/json; charset=utf-8".toMediaType()

    private fun raw(method: String, path: String, body: String? = null): JSONObject {
        val builder = Request.Builder()
            .url(BASE + path)
            .header("Content-Type", "application/json")
        if (API_KEY.isNotEmpty()) builder.header("X-API-Key", API_KEY)
        if (body != null) {
            builder.method(method, body.toRequestBody(json))
        } else {
            builder.method(method, null)
        }
        client.newCall(builder.build()).execute().use { response ->
            val payload = JSONObject(response.body?.string().orEmpty())
            if (!payload.optBoolean("ok")) {
                error(payload.optJSONObject("error")?.optString("message") ?: "请求失败")
            }
            return payload
        }
    }

    private fun data(method: String, path: String, body: String? = null): JSONObject =
        raw(method, path, body).optJSONObject("data") ?: JSONObject()

    fun health() = data("GET", "/health")

    fun devices(): List<JSONObject> {
        val array = raw("GET", "/devices").optJSONArray("data") ?: return emptyList()
        return (0 until array.length()).map { array.getJSONObject(it) }
    }

    fun setProperty(did: String, name: String, value: Any) {
        request("PUT", "/devices/$did/properties/$name", JSONObject().put("value", value).toString())
    }

    fun runAction(did: String, name: String) {
        request("POST", "/devices/$did/actions/$name", "{}")
    }
}
