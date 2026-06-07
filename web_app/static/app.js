// DOM Elements
const authBtn = document.getElementById('auth-btn');
const runBtn = document.getElementById('run-btn');
const queryInput = document.getElementById('query-input');
const authStatus = document.getElementById('auth-status');
const tokenDisplay = document.getElementById('token-display');
const tokenValue = document.getElementById('token-value');
const logsContainer = document.getElementById('logs-container');
const clearLogsBtn = document.getElementById('clear-logs-btn');

// Node Elements
const nodes = {
    client: document.getElementById('node-client'),
    router: document.getElementById('node-router'),
    interceptor: document.getElementById('node-interceptor'),
    remote: document.getElementById('node-remote'),
    mcp: document.getElementById('node-mcp'),
    bq: document.getElementById('node-bq')
};

// SVG Connector Lines
const connectors = {
    'client-router': document.getElementById('line-client-router'),
    'router-interceptor': document.getElementById('line-router-interceptor'),
    'interceptor-remote': document.getElementById('line-interceptor-remote'),
    'remote-mcp': document.getElementById('line-remote-mcp'),
    'mcp-bq': document.getElementById('line-mcp-bq')
};

let userToken = null;
let eventSource = null;

// Initialize layout paths
window.addEventListener('load', () => {
    updateConnectorPaths();
    checkAuthStatus();
});
window.addEventListener('resize', updateConnectorPaths);

// Calculate and set SVG connector line coordinates
function updateConnectorPaths() {
    const getAnchorPoints = (fromEl, toEl, direction) => {
        const fromRect = fromEl.getBoundingClientRect();
        const toRect = toEl.getBoundingClientRect();
        const containerRect = document.querySelector('.flow-container').getBoundingClientRect();

        const x1 = (fromRect.left - containerRect.left);
        const y1 = (fromRect.top - containerRect.top);
        const x2 = (toRect.left - containerRect.left);
        const y2 = (toRect.top - containerRect.top);

        if (direction === 'horizontal-right') {
            return {
                start: { x: x1 + fromRect.width, y: y1 + fromRect.height / 2 },
                end: { x: x2, y: y2 + toRect.height / 2 }
            };
        } else if (direction === 'horizontal-left') {
            return {
                start: { x: x1, y: y1 + fromRect.height / 2 },
                end: { x: x2 + toRect.width, y: y2 + toRect.height / 2 }
            };
        } else if (direction === 'vertical-down') {
            return {
                start: { x: x1 + fromRect.width / 2, y: y1 + fromRect.height },
                end: { x: x2 + toRect.width / 2, y: y2 }
            };
        }
    };

    // 1. Client -> Router (horizontal right)
    const p1 = getAnchorPoints(nodes.client, nodes.router, 'horizontal-right');
    connectors['client-router'].setAttribute('d', `M ${p1.start.x} ${p1.start.y} L ${p1.end.x} ${p1.end.y}`);

    // 2. Router -> Interceptor (horizontal right)
    const p2 = getAnchorPoints(nodes.router, nodes.interceptor, 'horizontal-right');
    connectors['router-interceptor'].setAttribute('d', `M ${p2.start.x} ${p2.start.y} L ${p2.end.x} ${p2.end.y}`);

    // 3. Interceptor -> Remote (vertical down)
    const p3 = getAnchorPoints(nodes.interceptor, nodes.remote, 'vertical-down');
    // Using a nice bezier curve for vertical flow
    const cpx1 = p3.start.x;
    const cpy1 = p3.start.y + (p3.end.y - p3.start.y) / 2;
    const cpx2 = p3.end.x;
    const cpy2 = cpy1;
    connectors['interceptor-remote'].setAttribute('d', `M ${p3.start.x} ${p3.start.y} C ${cpx1} ${cpy1}, ${cpx2} ${cpy2}, ${p3.end.x} ${p3.end.y}`);

    // 4. Remote -> MCP (horizontal left)
    const p4 = getAnchorPoints(nodes.remote, nodes.mcp, 'horizontal-left');
    connectors['remote-mcp'].setAttribute('d', `M ${p4.start.x} ${p4.start.y} L ${p4.end.x} ${p4.end.y}`);

    // 5. MCP -> BQ (horizontal left)
    const p5 = getAnchorPoints(nodes.mcp, nodes.bq, 'horizontal-left');
    connectors['mcp-bq'].setAttribute('d', `M ${p5.start.x} ${p5.start.y} L ${p5.end.x} ${p5.end.y}`);
}

// Animate token particle along SVG path
function animateToken(pathId, callback) {
    const path = connectors[pathId];
    const dot = document.getElementById('token-dot');
    if (!path || !dot) {
        if (callback) callback();
        return;
    }
    
    dot.classList.remove('hidden');
    const pathLength = path.getTotalLength();
    let start = null;
    const duration = 900; // ms

    function step(timestamp) {
        if (!start) start = timestamp;
        const progress = Math.min((timestamp - start) / duration, 1);
        const point = path.getPointAtLength(progress * pathLength);
        dot.setAttribute('cx', point.x);
        dot.setAttribute('cy', point.y);
        
        if (progress < 1) {
            window.requestAnimationFrame(step);
        } else {
            dot.classList.add('hidden');
            if (callback) callback();
        }
    }
    window.requestAnimationFrame(step);
}

// Console Logging Helpers
function addLog(text, className = 'system-log') {
    const entry = document.createElement('div');
    entry.className = `log-entry ${className}`;
    entry.innerText = `[${new Date().toLocaleTimeString()}] ${text}`;
    logsContainer.appendChild(entry);
    logsContainer.scrollTop = logsContainer.scrollHeight;
}

clearLogsBtn.addEventListener('click', () => {
    logsContainer.innerHTML = '';
});

// Step 1: Handle Authentication
authBtn.addEventListener('click', async () => {
    addLog('Initiating OAuth authorization flow...', 'oauth-log');
    
    authStatus.innerText = 'Initializing...';
    authStatus.className = 'badge badge-red';
    authBtn.disabled = true;

    try {
        const res = await fetch('/api/auth_url');
        const data = await res.json();
        
        // Define dimensions for pop-up window centered on screen
        const width = 600;
        const height = 650;
        const left = (window.innerWidth - width) / 2 + window.screenX;
        const top = (window.innerHeight - height) / 2 + window.screenY;
        
        const authWindow = window.open(
            data.url, 
            'Google Authorization', 
            `width=${width},height=${height},left=${left},top=${top},toolbar=no,menubar=no,scrollbars=yes`
        );
        
        authStatus.innerText = 'Pending Consent...';
        
        // Start polling for token status
        const pollInterval = setInterval(async () => {
            try {
                const statusRes = await fetch('/api/auth_status');
                const statusData = await statusRes.json();
                if (statusData.authenticated) {
                    clearInterval(pollInterval);
                    
                    // Close the pop-up window automatically
                    if (authWindow) {
                        authWindow.close();
                    }
                    
                    userToken = statusData.token;
                    authStatus.innerText = 'Authenticated';
                    authStatus.className = 'badge badge-green';
                    tokenValue.innerText = userToken;
                    tokenDisplay.classList.remove('hidden');
                    runBtn.disabled = false;
                    addLog('Successfully retrieved OAuth Access Token: ' + userToken.substring(0, 15) + '...', 'oauth-log');
                    
                    // Update Client Node
                    nodes.client.classList.add('node-success');
                    document.getElementById('node-client-token').innerText = userToken.substring(0, 15) + '...';
                }
            } catch (e) {
                console.error('Polling failed:', e);
            }
        }, 1000);
        
    } catch (e) {
        addLog('Failed to start auth flow: ' + e.message, 'error-log');
        authStatus.innerText = 'Auth Failed';
        authBtn.disabled = false;
    }
});

async function checkAuthStatus() {
    try {
        const res = await fetch('/api/auth_status');
        const data = await res.json();
        if (data.authenticated) {
            userToken = data.token;
            authStatus.innerText = 'Authenticated';
            authStatus.className = 'badge badge-green';
            tokenValue.innerText = userToken;
            tokenDisplay.classList.remove('hidden');
            runBtn.disabled = false;
            
            nodes.client.classList.add('node-success');
            document.getElementById('node-client-token').innerText = userToken.substring(0, 15) + '...';
        }
    } catch (e) {
        console.error(e);
    }
}

// Reset all visual nodes to default state
function resetVisualization() {
    Object.values(nodes).forEach(n => {
        n.className = 'node-item glass';
    });
    // keep client green if authenticated
    if (userToken) {
        nodes.client.classList.add('node-success');
    }
    Object.values(connectors).forEach(c => {
        c.className.baseVal = 'connector-line';
    });
}

// Step 2: Run Query Simulation
runBtn.addEventListener('click', () => {
    resetVisualization();
    const query = queryInput.value;
    addLog(`Running query: "${query}"`, 'system-log');

    // Establish Server-Sent Events (SSE) connection
    const url = `/api/simulate?query=${encodeURIComponent(query)}`;
    eventSource = new EventSource(url);

    eventSource.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log('SSE Event:', data);

        switch(data.type) {
            case 'start':
                addLog('Initializing agents runner...', 'system-log');
                break;
            case 'client_app':
                addLog('Client App: Triggering runner with token metadata...', 'oauth-log');
                nodes.client.classList.add('node-active');
                break;
            case 'router_agent_start':
                addLog('Router Agent: Received user query.', 'router-log');
                nodes.client.classList.remove('node-active');
                nodes.client.classList.add('node-success');
                
                animateToken('client-router', () => {
                    nodes.router.classList.add('node-active');
                    document.getElementById('node-router-action').innerText = 'Processing Query';
                });
                break;
            case 'router_agent_call':
                addLog('Router Agent: Decided to transfer task to sub-agent `remote_data_agent`.', 'router-log');
                break;
            case 'interceptor_start':
                addLog('A2A Interceptor: Catching function call request. Extracting user OAuth token.', 'interceptor-log');
                nodes.router.classList.remove('node-active');
                nodes.router.classList.add('node-success');
                
                animateToken('router-interceptor', () => {
                    nodes.interceptor.classList.add('node-active');
                    document.getElementById('node-interceptor-header').innerText = 'Injecting X-User-OAuth-Token';
                });
                break;
            case 'remote_agent_start':
                addLog('A2A Interceptor: Forwarding message to remote agent endpoint on Vertex AI.', 'interceptor-log');
                nodes.interceptor.classList.remove('node-active');
                nodes.interceptor.classList.add('node-success');
                
                animateToken('interceptor-remote', () => {
                    nodes.remote.classList.add('node-active');
                    document.getElementById('node-remote-oidc').innerText = 'Projects/.../reasoningEngines/...';
                });
                break;
            case 'remote_agent_oidc':
                addLog('Remote Agent: Running on Vertex AI. Resolving GCP SA OIDC token...', 'remote-log');
                addLog('Remote Agent: Fetched OIDC identity token from GCP Instance Metadata Server.', 'remote-log');
                document.getElementById('node-remote-oidc').innerText = 'OIDC Token Resolved';
                break;
            case 'mcp_connect_start':
                addLog('Remote Agent: Opening SSE connection to Cloud Run MCP Server...', 'remote-log');
                nodes.remote.classList.remove('node-active');
                nodes.remote.classList.add('node-success');
                
                animateToken('remote-mcp', () => {
                    nodes.mcp.classList.add('node-active');
                    document.getElementById('node-mcp-auth').innerText = 'OIDC Authenticated';
                });
                break;
            case 'mcp_mcp_init':
                addLog('Cloud Run MCP Server: Connection established (HTTP 200 OK). Initializing session.', 'mcp-log');
                break;
            case 'mcp_query_start':
                addLog('Cloud Run MCP Server: Received `get_popular_names` tool call. Extracting user BigQuery OAuth token.', 'mcp-log');
                nodes.mcp.classList.remove('node-active');
                nodes.mcp.classList.add('node-success');
                
                animateToken('mcp-bq', () => {
                    nodes.bq.classList.add('node-active');
                    document.getElementById('node-bq-status').innerText = 'Executing BigQuery Query';
                });
                break;
            case 'bq_query_run':
                addLog('BigQuery: Running SQL query on public dataset using User OAuth permissions...', 'bq-log');
                break;
            case 'bq_query_success':
                addLog('BigQuery: Query executed successfully. Returning results...', 'bq-log');
                nodes.bq.classList.remove('node-active');
                nodes.bq.classList.add('node-success');
                document.getElementById('node-bq-status').innerText = 'Query Completed';
                break;
            case 'final_result':
                addLog(`Result: ${data.text}`, 'system-log');
                break;
            case 'finished':
                addLog('Simulation execution completed successfully.', 'system-log');
                eventSource.close();
                break;
            case 'error':
                addLog(`Error: ${data.message}`, 'error-log');
                eventSource.close();
                // Mark active nodes as error
                Object.values(nodes).forEach(n => {
                    if (n.classList.contains('node-active')) {
                        n.classList.remove('node-active');
                        n.classList.add('node-error');
                    }
                });
                break;
        }
    };

    eventSource.onerror = (e) => {
        console.error('SSE Error:', e);
        addLog('SSE Connection closed.', 'system-log');
        eventSource.close();
    };
});
