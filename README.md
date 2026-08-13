# Social Video Downloader API

خدمة API مبنية بـ **Python + FastAPI** لتنزيل الوسائط العامة التي يملك المستخدم حق تنزيلها أو لديه إذن باستخدامها. الخدمة مناسبة لربط بوتات Telegram والمواقع والتطبيقات من خلال HTTP وJSON.

> لا تستخدم الخدمة لتنزيل محتوى محمي بحقوق نشر أو لتجاوز قيود المنصات أو الوصول إلى محتوى خاص. تقع مسؤولية قانونية استخدام الـ API على صاحب المفتاح والمستخدم النهائي.

## التشغيل المحلي

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 10000
```

بعد التشغيل افتح `http://localhost:10000/docs` لمشاهدة التوثيق التفاعلي.

## المتغيرات

| المتغير | الوصف | القيمة الافتراضية |
|---|---|---|
| `API_KEY` | المفتاح المطلوب في كل طلب | لا يوجد؛ يجب ضبطه |
| `MAX_FILE_SIZE_MB` | الحد الأقصى لحجم الملف | `200` |
| `PORT` | المنفذ الذي يستخدمه Render | `10000` |

## نقاط API

| المسار | الوظيفة |
|---|---|
| `GET /health` | فحص صحة الخدمة، ولا يحتاج مفتاحًا |
| `GET /v1/info?url=...` | جلب معلومات الوسائط دون تنزيل |
| `GET /v1/download?url=...&format=best` | إرجاع الملف مباشرة في استجابة HTTP |
| `GET /v1/download?url=...&format=audio` | إرجاع الصوت بصيغة MP3 عند توفر FFmpeg |

يمكن إرسال المفتاح بإحدى الطريقتين:

```http
X-API-Key: YOUR_API_KEY
```

أو:

```http
Authorization: Bearer YOUR_API_KEY
```

## أمثلة

### curl

```bash
curl -L \
  -H "X-API-Key: YOUR_API_KEY" \
  "https://YOUR-SERVICE.onrender.com/v1/download?url=https%3A%2F%2Fexample.com%2Fpublic-video" \
  -o video.mp4
```

### Python

```python
import requests

API_URL = "https://YOUR-SERVICE.onrender.com"
headers = {"X-API-Key": "YOUR_API_KEY"}
params = {"url": "https://example.com/public-video", "format": "best"}

response = requests.get(f"{API_URL}/v1/download", headers=headers, params=params, stream=True)
response.raise_for_status()
with open("video.mp4", "wb") as file:
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        if chunk:
            file.write(chunk)
```

### JavaScript / Node.js

```javascript
const fs = require("node:fs");

const api = new URL("https://YOUR-SERVICE.onrender.com/v1/download");
api.searchParams.set("url", "https://example.com/public-video");

const response = await fetch(api, {
  headers: { "X-API-Key": "YOUR_API_KEY" },
});
if (!response.ok) throw new Error(await response.text());
fs.writeFileSync("video.mp4", Buffer.from(await response.arrayBuffer()));
```

### PHP

```php
<?php
$url = 'https://YOUR-SERVICE.onrender.com/v1/download?url=' . urlencode('https://example.com/public-video');
$ch = curl_init($url);
curl_setopt_array($ch, [
    CURLOPT_HTTPHEADER => ['X-API-Key: YOUR_API_KEY'],
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_FOLLOWLOCATION => true,
]);
$data = curl_exec($ch);
if ($data === false) throw new Exception(curl_error($ch));
curl_close($ch);
file_put_contents('video.mp4', $data);
```

### Java

```java
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.StandardOpenOption;
import java.nio.file.Files;
import java.nio.file.Path;

URI uri = URI.create("https://YOUR-SERVICE.onrender.com/v1/download?url=https%3A%2F%2Fexample.com%2Fpublic-video");
HttpRequest request = HttpRequest.newBuilder(uri)
    .header("X-API-Key", "YOUR_API_KEY")
    .GET().build();
HttpResponse<byte[]> response = HttpClient.newHttpClient()
    .send(request, HttpResponse.BodyHandlers.ofByteArray());
if (response.statusCode() >= 400) throw new RuntimeException(new String(response.body()));
Files.write(Path.of("video.mp4"), response.body(), StandardOpenOption.CREATE);
```

## مثال الحصول على المعلومات

```bash
curl -H "X-API-Key: YOUR_API_KEY" \
  --get "https://YOUR-SERVICE.onrender.com/v1/info" \
  --data-urlencode "url=https://example.com/public-video"
```

الاستجابة تكون JSON شبيهة بالتالي:

```json
{
  "id": "abc123",
  "title": "Public video",
  "duration_seconds": 42,
  "thumbnail": "https://example.com/thumb.jpg",
  "extractor": "Example",
  "available": true
}
```

## النشر على Render

ارفع المشروع إلى GitHub، ثم في Render اختر **New > Blueprint** واربط المستودع. سيقرأ Render ملف `render.yaml` وينشئ الخدمة. بعد الإنشاء، انسخ قيمة `API_KEY` من Environment إلى مكان آمن ولا تضعها في كود البوت أو الواجهة الأمامية.

يمكن أيضًا اختيار **New > Web Service**، وتحديد البيئة Docker، ثم ضبط أمر التشغيل تلقائيًا من `Dockerfile`. يجب أن يكون فحص الصحة على `/health`.

## ملاحظات الإنتاج

هذه النسخة تعيد الملف مباشرة ولا تخزنه تخزينًا دائمًا، وهو مناسب للبدء لكنه يستهلك ذاكرة وزمن الطلب أثناء التنزيل. عند ارتفاع الاستخدام، أضف Redis وطابور مهام وتخزينًا مثل S3/R2، ثم اجعل نقطة التنزيل تعيد `job_id` بدل إبقاء الطلب مفتوحًا. كما يجب إضافة نظام حصص ومعدل طلبات لكل مفتاح قبل توزيع المفاتيح على عدد كبير من العملاء.
