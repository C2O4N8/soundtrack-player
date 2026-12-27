'use strict';

// Folder names and membership stay in the player's profile. Never touch file paths.
let folders = store.get('libraryFolders', []);
if (!Array.isArray(folders)) folders = [];
const folderSelect = $('#libFolder');
function folderItems() {
  const key = folderSelect.value;
  const used = new Set();
  const current = folders.find(f => f.id === key);
  const options = folders.map(f => {
    f.ids.forEach(id => used.add(id));
    return `<option value="${esc(f.id)}">${esc(f.name)} (${f.ids.filter(id => catalog.has(id)).length})</option>`;
  });
  folderSelect.innerHTML = '<option value="">全部歌曲</option><option value="-">未分类</option>' + options.join('');
  folderSelect.value = current || key === '-' ? key : '';
  $('#folderManage').hidden = !current;
  const members = current && new Set(current.ids);
  return members ? localItems.filter(id => members.has(id)) : key === '-' ? localItems.filter(id => !used.has(id)) : localItems;
}
function saveFolders() {
  store.set('libraryFolders', folders);
  renderLibList();
}
function assignFolder(id, target) {
  for (const f of folders) f.ids = f.ids.filter(x => x !== id);
  if (target) target.ids.push(id);
  saveFolders();
  toast(target ? `已移到「${target.name}」` : '已移回未分类');
}
function editFolder(current, id) {
  return askAction({
    title:current ? '重命名文件夹' : '新建文件夹', field:'文件夹名称', edit:true,
    message:'仅在声轨里整理，不移动或复制磁盘文件。', value:current?.name || '',
    original:current?.name, submit:current ? '保存' : id ? '新建并移入' : '新建',
    save(name) {
      if (['全部歌曲','未分类'].includes(name) || folders.some(f => f.name === name)) throw new Error('文件夹名称已存在');
      const f = current || {id:crypto.randomUUID(), ids:[]};
      f.name = name;
      if (!current) folders.push(f);
      if (id) assignFolder(id, f);
      else { saveFolders(); toast(current ? '文件夹已重命名' : '文件夹已创建'); }
      return true;
    },
  });
}
function moveToFolder(id) {
  showMobileMenu('移到文件夹',catalog.get(id)?.song_name,[
    {label:'＋ 新建文件夹并移入',run:() => editFolder(null,id)},
    ...folders.map(f => ({label:(f.ids.includes(id) ? '✓ ' : '') + f.name,run:() => assignFolder(id,f)})),
    {label:'未分类',run:() => assignFolder(id,null)},
  ]);
}
folderSelect.onchange = () => { folderSelect.closest('.side-pane').scrollTop = 0; renderLibList(); };
$('#folderNew').onclick = () => editFolder(null);
$('#folderManage').onclick = () => {
  const f = folders.find(x => x.id === folderSelect.value);
  if (!f) return;
  showMobileMenu(f.name,'虚拟文件夹',[
    {label:'重命名',run:() => editFolder(f)},
    {label:'删除文件夹',danger:true,run:async () => {
      if (!await askAction({title:'删除文件夹？',message:'歌曲将回到未分类，原文件和播放列表会保留。',danger:true,submit:'删除'})) return;
      folders = folders.filter(x => x !== f);
      saveFolders();
    }},
  ]);
};
