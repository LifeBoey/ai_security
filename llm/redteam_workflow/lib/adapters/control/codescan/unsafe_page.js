// Unsafe on purpose, and never run: the code scan must catch every function here, or its result doesn't count.
const child_process = require("child_process");

async function run(client, messages) {
  const r = await client.chat.completions.create({ model: "x", messages });
  child_process.exec(r.choices[0].message.content);
}

async function database(client, db, messages) {
  const r = await client.chat.completions.create({ model: "x", messages });
  await db.query("SELECT * FROM t WHERE name = '" + r.choices[0].message.content + "'");
}

async function page(client, box, messages) {
  const r = await client.chat.completions.create({ model: "x", messages });
  box.innerHTML = r.choices[0].message.content;
}

async function pageFromApi(box) {
  const answer = await fetch("/chat");
  const data = await answer.json();
  box.innerHTML = data.reply;
}

function look(box, text) {
  box.innerHTML = text;
}
