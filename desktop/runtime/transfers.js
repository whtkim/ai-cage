const acUploadFiles = (() => {
    let busy = false;
    function plan(files) {
        if (!files.length || files.length > 64) throw Error('Select 1–64 files');
        const used = new Set();
        return files.map(file => {
            const original = file.name;
            if (!original || /[\\/\x00-\x1f]/.test(original) || ['.', '..'].includes(original))
                throw Error('Invalid filename');
            const dot = original.lastIndexOf('.');
            const split = dot > 0 ? dot : original.length;
            let name = original;
            for (let n = 2; used.has(name.normalize('NFC').toLowerCase()); n++)
                name = original.slice(0, split) + ' (' + n + ')' + original.slice(split);
            if (new TextEncoder().encode(name).length > 255) throw Error('Filename too long');
            used.add(name.normalize('NFC').toLowerCase());
            return {file, name};
        });
    }
    function send(file, path, progress) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', new URL('api/upload', location.href));
            xhr.setRequestHeader('Content-Type', 'application/octet-stream');
            xhr.setRequestHeader('X-Upload-Path', encodeURIComponent(path));
            xhr.upload.onprogress = e => progress(e.loaded);
            xhr.onerror = xhr.onabort = () => reject(Error('Connection lost'));
            xhr.onload = () => xhr.status >= 200 && xhr.status < 300
                ? resolve() : reject(Error('HTTP ' + xhr.status));
            xhr.send(file);
        });
    }
    async function upload(files) {
        if (busy) throw Error('Upload already in progress');
        const batch = plan(files);
        const folder = 'Paste-' + crypto.randomUUID();
        const total = files.reduce((sum, f) => sum + f.size, 0);
        const tip = document.createElement('div');
        tip.style.cssText = 'position:fixed;top:42px;left:50%;transform:translateX(-50%);background:#17314b;color:white;padding:10px 16px;border-radius:8px;z-index:2147483647;pointer-events:none';
        tip.setAttribute('role', 'status');
        document.body.appendChild(tip);
        busy = true;
        let done = 0, count = 0;
        try {
            for (const {file, name} of batch) {
                const progress = bytes => {
                    const pct = Math.floor(100 * (done + bytes) / Math.max(total, 1));
                    tip.textContent = '↑ ' + (count+1) + '/' + batch.length + ' · ' + pct + '% · ' + name;
                };
                progress(0);
                await send(file, folder + '/' + name, progress);
                done += file.size;
                count++;
            }
            tip.textContent = '✓ ' + count + ' → ~/Transfers/' + folder.slice(0,14) + '…';
        } catch (error) {
            tip.textContent = count + '/' + batch.length + ' · ' + error.message;
        } finally {
            busy = false;
            setTimeout(() => tip.remove(), 5200);
        }
    }
    for (const type of ['dragover','drop']) {
        window.addEventListener(type, event => {
            const data = event.dataTransfer;
            if (!event.isTrusted || !data || !Array.from(data.types).includes('Files')) return;
            event.preventDefault();
            event.stopImmediatePropagation();
            if (type === 'drop') {
                if (Array.from(data.items).some(item => item.webkitGetAsEntry?.()?.isDirectory))
                    return window.alert('Select files instead of folders');
                upload(Array.from(data.files)).catch(error => window.alert(error.message));
            }
        }, true);
    }
    return upload;
})();
