const grid = document.querySelector("#artist-grid");

function initialOf(name) {
  const trimmed = (name || "").trim();
  return trimmed ? trimmed[0] : "?";
}

function profileNode(pixivId) {
  const id = String(pixivId || "").trim();
  if (!/^\d+$/.test(id)) {
    const span = document.createElement("span");
    span.className = "profile is-empty";
    span.textContent = "待填写";
    return span;
  }

  const link = document.createElement("a");
  link.className = "profile";
  link.href = `https://www.pixiv.net/users/${id}`;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = "在 Pixiv 打开";
  return link;
}

function renderCard(artist) {
  const card = document.createElement("li");
  card.className = "card";

  const top = document.createElement("div");
  top.className = "card-top";

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.style.background = artist.color || "#e85d75";
  avatar.textContent = initialOf(artist.name);

  const title = document.createElement("h2");
  title.textContent = artist.name || "未命名";

  top.append(avatar, title);

  const note = document.createElement("p");
  note.className = "note";
  note.textContent = artist.note || "";

  const tags = document.createElement("ul");
  tags.className = "tags";
  (artist.tags || []).forEach((tag) => {
    const item = document.createElement("li");
    item.textContent = tag;
    tags.append(item);
  });

  card.append(top, note, tags, profileNode(artist.pixivId));
  return card;
}

(Array.isArray(ARTISTS) ? ARTISTS : []).forEach((artist) => {
  grid.append(renderCard(artist));
});
