function waitForIce(peer, signal) {
    if (peer.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise((resolve, reject) => {
        function finish(error) {
            peer.removeEventListener('icegatheringstatechange', check);
            signal.removeEventListener('abort', abort);
            if (error) reject(error);
            else resolve();
        }
        function check() { if (peer.iceGatheringState === 'complete') finish(); }
        function abort() { finish(signal.reason); }
        peer.addEventListener('icegatheringstatechange', check);
        signal.addEventListener('abort', abort, {once: true});
        if (signal.aborted) abort();
        else check();
    });
}

function deleteSession(url) {
    if (url) fetch(url, {method: 'DELETE', keepalive: true, signal: AbortSignal.timeout(3000)}).catch(() => {});
}

function watchCamera(video, endpoint, onStatus) {
    let active = true;
    let session, retry;

    function closeSession() {
        const previous = session;
        session = undefined;
        if (!previous) return;
        clearTimeout(previous.startTimeout);
        previous.controller.abort();
        previous.peer.close();
        if (previous.callback !== undefined) video.cancelVideoFrameCallback(previous.callback);
        video.srcObject = null;
        deleteSession(previous.url);
    }

    function reconnect(current, detail) {
        if (!active || session !== current) return;
        closeSession();
        onStatus(detail);
        retry = setTimeout(connect, 2000);
    }

    async function connect() {
        if (!active || session) return;
        onStatus('Connessione WebRTC…');
        let current;
        try {
            const peer = new RTCPeerConnection();
            const controller = new AbortController();
            current = session = {peer, controller, lastFrame: 0};
            current.startTimeout = setTimeout(() => reconnect(current, 'Avvio video scaduto · riprovo…'), 22000);
            peer.addTransceiver('video', {direction: 'recvonly'});
            const observe = now => {
                if (session !== current) return;
                if (!current.lastFrame) onStatus('');
                current.lastFrame = now;
                current.callback = video.requestVideoFrameCallback(observe);
            };
            peer.ontrack = ({streams, track}) => {
                if (session !== current) return;
                video.srcObject = streams[0] ?? new MediaStream([track]);
                current.callback = video.requestVideoFrameCallback(observe);
                video.play().catch(() => reconnect(current, 'Riproduzione video interrotta · riprovo…'));
            };
            peer.onconnectionstatechange = () => {
                if (session !== current) return;
                if (peer.connectionState === 'connected') {
                    clearTimeout(current.startTimeout);
                    current.connectedAt = performance.now();
                } else if (['failed', 'disconnected', 'closed'].includes(peer.connectionState)) {
                    reconnect(current, 'Video scollegato · riprovo…');
                }
            };
            await peer.setLocalDescription(await peer.createOffer());
            await waitForIce(peer, controller.signal);
            const response = await fetch(endpoint, {method: 'POST', headers: {'Content-Type': 'application/sdp'},
                body: peer.localDescription.sdp, signal: controller.signal});
            if (response.status !== 201) throw new Error('Video HTTP ' + response.status);
            const location = response.headers.get('Location');
            if (location) {
                const url = new URL(location, endpoint);
                if (url.origin === endpoint.origin && url.pathname.startsWith(endpoint.pathname + '/')) current.url = url;
            }
            if (session !== current) {
                deleteSession(current.url);
                return;
            }
            await peer.setRemoteDescription({type: 'answer', sdp: await response.text()});
        } catch (error) {
            reconnect(current, (error.message || 'Video indisponibile') + ' · riprovo…');
        }
    }

    if (typeof video.requestVideoFrameCallback !== 'function' || typeof RTCPeerConnection !== 'function') {
        onStatus('Browser senza supporto WebRTC');
        return () => {};
    }

    function visible() {
        if (session && !document.hidden) session.visibleAt = performance.now();
    }
    document.addEventListener('visibilitychange', visible);
    const watchdog = setInterval(() => {
        if (!session?.connectedAt || document.hidden) return;
        const updatedAt = Math.max(session.lastFrame, session.connectedAt, session.visibleAt ?? 0);
        if (performance.now() - updatedAt > 5000) reconnect(session, 'Video fermo · riprovo…');
    }, 500);
    connect();
    return () => {
        active = false;
        clearTimeout(retry);
        clearInterval(watchdog);
        document.removeEventListener('visibilitychange', visible);
        closeSession();
    };
}

export function createCameraStreams(origin, mainVideo, showMainStatus) {
    const players = new Map();
    return feeds => {
        for (const [key, player] of players) {
            const feed = feeds.get(key);
            if (feed?.video === player.video && feed.fps === player.fps) continue;
            player.stop();
            players.delete(key);
        }
        for (const [key, feed] of feeds) {
            if (players.has(key)) continue;
            const endpoint = new URL(`/${key}-${feed.fps}/whep`, origin);
            endpoint.port = '8443';
            const onStatus = feed.video === mainVideo ? showMainStatus : () => {};
            players.set(key, {...feed, stop: watchCamera(feed.video, endpoint, onStatus)});
        }
    };
}
