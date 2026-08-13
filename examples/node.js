const fs = require("node:fs");

const API_KEY = "ضع_مفتاح_API_هنا";
const VIDEO_URL = "ضع_رابط_فيديو_عام_هنا";
const API_BASE = "https://YOUR-SERVICE.onrender.com";

async function getInfo() {
  const endpoint = new URL(`${API_BASE}/v1/info`);
  endpoint.searchParams.set("url", VIDEO_URL);
  const response = await fetch(endpoint, { headers: { "X-API-Key": API_KEY } });
  if (!response.ok) throw new Error(`Info error ${response.status}: ${await response.text()}`);
  return response.json();
}

async function download(quality = "720p") {
  const endpoint = new URL(`${API_BASE}/v1/download`);
  endpoint.searchParams.set("url", VIDEO_URL);
  endpoint.searchParams.set("quality", quality);
  const response = await fetch(endpoint, { headers: { "X-API-Key": API_KEY } });
  if (!response.ok) throw new Error(`Download error ${response.status}: ${await response.text()}`);
  const buffer = Buffer.from(await response.arrayBuffer());
  const filename = quality === "audio" ? "audio.mp3" : `video-${quality}.mp4`;
  fs.writeFileSync(filename, buffer);
  console.log(`Saved ${filename} (${buffer.length} bytes)`);
}

(async () => {
  const info = await getInfo();
  console.log({
    title: info.title,
    thumbnail: info.thumbnail,
    description: info.description,
    views: info.view_count,
    likes: info.like_count,
    comments: info.comment_count,
    qualities: info.qualities,
  });

  await download("720p");
  // للصوت: await download("audio");
  // لجودة أخرى: await download("1080p");
})().catch((error) => console.error(error.message));
