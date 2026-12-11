const API_BASE = "https://localhost:5000";

const form = document.querySelector("#search-form");
const input = document.querySelector("#city-input");
const button = document.querySelector("#search-button");
const statusBox = document.querySelector("#status");
const results = document.querySelector("#results");

// HTML要素にテキストを設定する
function setText(id, value) {
    document.querySelector(`#${id}`).textContent =
        value === null || value === undefined || value === "" ? "--" : value;
}

// 検索状態を表示する
function status(message, error = false) {
    statusBox.textContent = message;
    statusBox.classList.toggle("error", error);
}

// 観光スポットを表示する
function renderAttractions(items) {
    const container = document.querySelector("#attractions");
    container.replaceChildren();

    if (!items || items.length === 0) {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "周辺の観光スポット情報が見つかりませんでした。";
        container.append(empty);
        return;
    }
    items.forEach(item => {
        const card = document.createElement("article");
        card.className = "spot-card";

        if (item.thumbnail) {
            const image = document.createElement("img");
            image.src = item.thumbnail;
            image.alt = item.title || "観光スポット";
            image.loading = "lazy";
            card.append(image);
        }
        const title = document.createElement("h3");
        title.textContent = item.title || "名称不明";
        const description = document.createElement("p");
        const text = item.description || "説明はWikipediaに掲載されていません。";
        description.textContent =
            text.length > 260 ? text.slice(0, 260) + "..." : text;
        card.append(title, description);
        if (item.wikipedia_url) {
            const link = document.createElement("a");
            link.href = item.wikipedia_url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = "Wikipediaで詳しく見る";
            card.append(link);
        }
        container.append(card);
    });
}

// APIから取得した都市情報を画面に表示する
function render(data) {
    const city = data.city || {};
    const country = data.country || {};
    setText("city-name", city.name);
    setText("city-address", city.display_name);
    setText("country-name", city.country);
    setText("latitude", city.latitude);
    setText("longitude", city.longitude);
    setText("official-name", country.official_name);

    setText(
        "capital",
        Array.isArray(country.capital) ? country.capital.join(", ") : "--"
    );
    setText("region", country.region);
    setText(
        "population",
        typeof country.population === "number"
            ? country.population.toLocaleString("ja-JP")
            : "--"
    );

    // 国旗を表示する
    console.log("検索結果の国情報：", country);
    console.log("国旗画像URL：", country.flag_png);
    const flag = document.querySelector("#flag");
    flag.replaceChildren();

    if (country.flag_png) {
        const img = document.createElement("img");
        img.src = country.flag_png;
        img.alt = "国旗";
        flag.append(img);
    }
    renderAttractions(data.attractions);
    setText(
        "sources",
        `データ提供：${(data.data_sources || []).join(" / ")}`
    );
    results.classList.remove("hidden");
}

// 検索ボタンが押されたときの処理
form.addEventListener("submit", async event => {
    event.preventDefault();

    const city = input.value.trim();

    if (!city) {
        return status("都市名を入力してください。", true);
    }
    button.disabled = true;
    button.querySelector("span").textContent = "検索中...";
    results.classList.add("hidden");
    status(`${city} の情報を取得しています...`);
    try {
        const response = await fetch(
            `${API_BASE}/api/city?name=${encodeURIComponent(city)}`
        );
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "検索に失敗しました。");
        }
        render(data);
        status(`${city} の情報を取得しました。`);
    } catch (error) {
        status(
            `${error.message} Flaskサーバーとインターネット接続を確認してください。`,
            true
        );
    } finally {
        button.disabled = false;
        button.querySelector("span").textContent = "検索する";
    }
});
