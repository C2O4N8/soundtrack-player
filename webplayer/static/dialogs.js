'use strict';

// Native <dialog> supplies modality, a focus trap and focus restoration.
// Don't dismiss a dialog when a drag started over its input or scrollbar.
function bindDialogCancel(dialog, cancel) {
  function outside(e) {
    const r = dialog.getBoundingClientRect();
    return e.target === dialog && (e.clientX < r.left || e.clientX > r.right ||
      e.clientY < r.top || e.clientY > r.bottom);
  }
  let pressedOutside = false;
  dialog.addEventListener('pointerdown', e => { pressedOutside = outside(e); });
  dialog.addEventListener('click', e => {
    if (pressedOutside && outside(e)) cancel();
    pressedOutside = false;
  });
  dialog.addEventListener('cancel', e => { e.preventDefault(); cancel(); });
}

// Keep secondary actions within thumb reach without hiding the primary + button.
const showMobileMenu = (() => {
  const menu = $('#mobileMenu'), list = $('#mobileMenuActions');
  const close = () => { menu.close(); list.replaceChildren(); };
  bindDialogCancel(menu, close);
  $('#mobileMenuClose').onclick = close;
  return (title, subtitle, actions) => {
    $('#mobileMenuTitle').textContent = title;
    $('#mobileMenuSub').textContent = subtitle;
    $('#mobileMenuSub').hidden = !subtitle;
    list.replaceChildren(...actions.map(({label, run, href, danger}) => {
      const el = document.createElement(href ? 'a' : 'button');
      el.textContent = label;
      if (danger) el.className = 'danger';
      if (href) { el.href = href; el.download = ''; }
      else el.type = 'button';
      el.onclick = () => { close(); run?.(); };
      return el;
    }));
    menu.showModal();
  };
})();

const askAction = (() => {
  const dialog = $('#actionDialog'), form = $('#actionForm');
  const input = $('#actionInput'), submit = $('#actionSubmit');
  const cancel = $('#actionCancel'), close = $('#actionClose'), error = $('#actionError');
  let action = null, busy = false;

  function finish(result = null) {
    if (!action || busy) return;
    const {resolve} = action;
    action = null;
    dialog.close();
    form.reset();
    resolve(result);
  }

  function showError(text = '') {
    error.hidden = !text;
    error.textContent = text;
    input.setAttribute('aria-invalid', String(!!text));
  }

  function validate() {
    const text = input.value.trim();
    const length = Array.from(text).length;
    $('#actionCount').textContent = length + ' / 60';
    const invalid = action.edit && (!text || length > 60 || text === action.original);
    submit.disabled = busy || invalid;
    if (action.edit && !text && input.value) showError('名称不能为空');
    else if (action.edit && length > 60) showError('名称最多 60 个字');
    else showError();
    return !invalid;
  }

  function setBusy(value) {
    busy = value;
    dialog.setAttribute('aria-busy', String(busy));
    input.readOnly = busy;
    submit.textContent = busy ? '正在保存…' : action.submit;
    cancel.disabled = close.disabled = busy;
    validate();
  }

  input.addEventListener('input', validate);
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.isComposing) e.preventDefault();
  });
  cancel.onclick = close.onclick = () => finish();
  bindDialogCancel(dialog, () => finish());
  form.onsubmit = async e => {
    e.preventDefault();
    if (!action || busy || !validate()) return;
    if (!action.save) { finish(true); return; }
    setBusy(true);
    try {
      const result = await action.save(input.value.trim());
      setBusy(false);
      finish(result);
    } catch (err) {
      setBusy(false);
      showError(err.message || '保存失败，请重试');
      if (action.edit) { input.focus(); input.select(); }
    }
  };

  return options => new Promise(resolve => {
    if (action) { resolve(null); return; }
    action = {...options, resolve};
    $('#actionTitle').textContent = options.title;
    $('#actionMessage').textContent = options.message || '';
    $('#actionMessage').hidden = !options.message;
    $('#actionField').hidden = !options.edit;
    $('#actionField label').firstChild.textContent = (options.field || '播放列表名称') + ' ';
    input.placeholder = '输入' + (options.field || '播放列表名称');
    input.disabled = !options.edit;
    input.value = options.value || '';
    submit.className = 'mini-btn ' + (options.danger ? 'danger' : 'accent');
    setBusy(false);
    dialog.showModal();
    if (options.edit) { input.focus(); input.select(); }
    else cancel.focus();
  });
})();
