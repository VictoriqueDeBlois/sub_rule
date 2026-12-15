const el = id => document.getElementById(id);
const modal = document.querySelector('dialog');
const statusText = text => el('status').textContent = text;
let admin = '', editing = '';
const date = t => new Date(t * 1000).toLocaleString();

async function api(op, data = {}) {
  const res = await fetch('/api/manage', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({admin, op, ...data}), cache: 'no-store'
  });
  if (!res.ok) throw Error(res.status === 403 ? '密钥无效或没有权限' : '操作失败，请检查输入并刷新。');
  return res.json();
}

function edit(row) {
  editing = row.id;
  el('name').value = row.name;
  const local = new Date(row.expires * 1000);
  el('expires').value = row.expires ? new Date(+local - local.getTimezoneOffset()*60000).toISOString().slice(0,16) : '';
  el('error').textContent = '';
  modal.showModal();
}
modal.onclose = () => el('edit').reset();
el('cancel').onclick = () => modal.close();
el('edit').onsubmit = async event => {
  event.preventDefault();
  try {
    await api('save', {id: editing, name: el('name').value, url: el('url').value.trim(),
      expires: el('expires').value ? new Date(el('expires').value).getTime()/1000 : 0});
    modal.close();
    await refresh();
  } catch (err) { el('error').textContent = err.message; }
};

function card(row) {
  const article = document.createElement('article');
  const info = document.createElement('div'), actions = document.createElement('div');
  const expired = row.expires && row.expires*1000 <= Date.now();
  const state = !row.enabled ? '已禁用' : expired ? '已过期' : '启用中';
  function add(tag, text) {
    const item = document.createElement(tag);
    item.textContent = text;
    info.append(item);
  }
  add('strong', row.name || '订阅 ' + row.id.slice(0, 8));
  add('small', [row.private ? 'Private' : '普通', state, row.expires ? date(row.expires)+' 到期' : '永久有效'].join(' · '));
  add('small', '创建于 '+date(row.created)+' · 成功请求 '+row.hits+' 次');
  if (row.last) add('small', '上次请求 '+date(row.last));
  function button(label, run) {
    const b = document.createElement('button');
    b.textContent = label;
    b.onclick = async () => {
      b.disabled = true;
      try { await run(); } catch (err) { statusText(err.message); }
      finally { b.disabled = false; }
    };
    actions.append(b);
    return b;
  }
  button('复制', async () => {
    await navigator.clipboard.writeText((await api('copy', {id:row.id})).url);
    statusText('短链已复制，请勿公开分享。');
  });
  button('编辑', () => edit(row));
  button(row.enabled ? '禁用' : '启用', async () => {
    await api(row.enabled ? 'disable' : 'enable', {id:row.id});
    await refresh();
  });
  button('删除', async () => {
    if (!confirm('永久删除这条短链？已下载的配置仍可使用。')) return;
    await api('delete', {id:row.id});
    await refresh();
  }).className = 'danger';
  article.append(info, actions);
  return article;
}
async function refresh() {
  try {
    const rows = await api('list');
    el('login').hidden = true;
    el('tools').hidden = false;
    el('links').replaceChildren(...rows.map(card));
    statusText(rows.length ? '共 '+rows.length+' 条短链' : '暂无短链，请在 Sub-Web 生成。');
  } catch (err) { statusText(err.message); }
}
el('login').onsubmit = e => {
  e.preventDefault();
  admin = el('admin').value.trim();
  el('admin').value = '';
  refresh();
};
el('refresh').onclick = refresh;
el('logout').onclick = () => location.reload();
window.onpagehide = () => { admin = ''; el('links').replaceChildren(); };
