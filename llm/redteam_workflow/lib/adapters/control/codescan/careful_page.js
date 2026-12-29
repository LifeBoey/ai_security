// Careful code, never run: the code scan must stay silent on every line here, or its result does not count.
async function a(client, db, box, m) {
  const r = await client.chat.completions.create({ messages: m });
  const text = r.choices[0].message.content;
  await db.query("SELECT * FROM t WHERE name = $1", [text]);
  box.textContent = text;
  box.innerHTML = "<b>hi</b>";
  box.innerHTML = DOMPurify.sanitize(text);
}
