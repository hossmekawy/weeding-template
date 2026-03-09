document.addEventListener('DOMContentLoaded', () => {

    const loginOverlay = document.getElementById('loginOverlay');
    const dashboard = document.getElementById('dashboard');
    const loginError = document.getElementById('loginError');
    const usernameInput = document.getElementById('username');
    const passwordInput = document.getElementById('password');
    const loginBtn = document.getElementById('loginBtn');
    const logoutBtn = document.getElementById('logoutBtn');

    const messagesTableBody = document.getElementById('messagesTableBody');
    const noMessages = document.getElementById('noMessages');
    const refreshBtn = document.getElementById('refreshBtn');

    const uploadMusicBtn = document.getElementById('uploadMusicBtn');
    const uploadHeroBtn = document.getElementById('uploadHeroBtn');
    const musicFile = document.getElementById('musicFile');
    const heroFile = document.getElementById('heroFile');
    const uploadStatus = document.getElementById('uploadStatus');

    const downloadPdfBtn = document.getElementById('downloadPdfBtn');

    // Image Modal Elements
    const imageModal = document.getElementById('imageModal');
    const modalImage = document.getElementById('modalImage');
    const closeImageModal = document.getElementById('closeImageModal');

    // Base64 encode credentials for Basic Auth
    function getAuthHeaders() {
        const u = localStorage.getItem('adminUser');
        const p = localStorage.getItem('adminPass');
        if (!u || !p) return null;
        return {
            'Authorization': 'Basic ' + btoa(u + ':' + p)
        };
    }

    // Check if Already Logged In
    if (getAuthHeaders()) {
        loadDashboard();
    }

    // Login Action
    loginBtn.addEventListener('click', () => {
        const u = usernameInput.value.trim();
        const p = passwordInput.value.trim();
        if (!u || !p) return;

        // Save temporarily to test
        localStorage.setItem('adminUser', u);
        localStorage.setItem('adminPass', p);

        // Test credentials by fetching messages
        loadDashboard(true);
    });

    // Handle Enter Key
    passwordInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') loginBtn.click();
    });

    // Logout Action
    logoutBtn.addEventListener('click', () => {
        localStorage.removeItem('adminUser');
        localStorage.removeItem('adminPass');
        dashboard.classList.add('hidden');
        loginOverlay.classList.remove('hidden');
        usernameInput.value = '';
        passwordInput.value = '';
    });

    // Load Dashboard Data
    async function loadDashboard(isLoginAttempt = false) {
        const headers = getAuthHeaders();
        if (!headers) return;

        try {
            const btnOriginalText = loginBtn.innerText;
            if (isLoginAttempt) loginBtn.innerText = 'Verifying...';

            const response = await fetch('/api/admin/messages', { headers });

            if (isLoginAttempt) loginBtn.innerText = btnOriginalText;

            if (response.ok) {
                const data = await response.json();
                // Show dashboard
                loginOverlay.classList.add('hidden');
                dashboard.classList.remove('hidden');
                loginError.classList.add('hidden');

                renderMessages(data.data);
            } else {
                if (isLoginAttempt) {
                    throw new Error('Invalid credentials');
                } else {
                    // Invalid token on reload, force logout
                    logoutBtn.click();
                }
            }
        } catch (error) {
            console.error(error);
            if (isLoginAttempt) {
                localStorage.removeItem('adminUser');
                localStorage.removeItem('adminPass');
                loginError.textContent = 'Invalid username or password.';
                loginError.classList.remove('hidden');
            }
        }
    }

    refreshBtn.addEventListener('click', () => loadDashboard());

    // Render Messages to Table
    function renderMessages(messages) {
        messagesTableBody.innerHTML = '';

        if (!messages || messages.length === 0) {
            noMessages.classList.remove('hidden');
            return;
        }

        noMessages.classList.add('hidden');

        messages.forEach(msg => {
            const tr = document.createElement('tr');
            tr.className = 'hover:bg-gray-50 transition border-b border-gray-100 last:border-0';

            // Format date
            const d = new Date(msg.created_at + 'Z'); // SQLite timestamp is UTC
            const dateStr = d.toLocaleString();

            // Image handling
            let imageHtml = '<span class="text-gray-400 text-xs italic">No drawing</span>';
            if (msg.image_filename) {
                imageHtml = `<img src="/api/media/${msg.image_filename}" class="h-16 w-32 object-contain bg-white border border-gray-200 rounded cursor-pointer hover:shadow-md transition" onclick="openImageModal('/api/media/${msg.image_filename}')" alt="Drawing">`;
            }

            tr.innerHTML = `
                <td class="px-6 py-4 whitespace-nowrap text-gray-500">${dateStr}</td>
                <td class="px-6 py-4 whitespace-nowrap font-medium text-gray-900">${escapeHtml(msg.sender_name)}</td>
                <td class="px-6 py-4 text-gray-700 min-w-[200px] break-words whitespace-pre-wrap">${escapeHtml(msg.message_text)}</td>
                <td class="px-6 py-4">${imageHtml}</td>
            `;
            messagesTableBody.appendChild(tr);
        });
    }

    // Utility: Image Modal
    window.openImageModal = function (src) {
        modalImage.src = src;
        imageModal.classList.remove('hidden');
    }

    closeImageModal.addEventListener('click', () => {
        imageModal.classList.add('hidden');
        modalImage.src = '';
    });

    imageModal.addEventListener('click', (e) => {
        if (e.target === imageModal) {
            imageModal.classList.add('hidden');
            modalImage.src = '';
        }
    });

    // Utility: Escape HTML to prevent XSS
    function escapeHtml(unsafe) {
        if (!unsafe) return '';
        return unsafe
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // Media Upload Handlers
    async function uploadMedia(fileInput, type) {
        const file = fileInput.files[0];
        if (!file) {
            showStatus('Please select a file first.', 'error');
            return;
        }

        const formData = new FormData();
        formData.append('file', file);
        formData.append('type', type);

        try {
            const headers = getAuthHeaders(); // Fetch uses FormData natively, don't set Content-Type header! Make sure to set Authorization.

            showStatus('Uploading...', 'info');

            const reqHeaders = new Headers();
            if (headers['Authorization']) {
                reqHeaders.append('Authorization', headers['Authorization']);
            }

            const response = await fetch('/api/admin/upload-media', {
                method: 'POST',
                headers: reqHeaders,
                body: formData
            });

            const data = await response.json();

            if (response.ok) {
                showStatus(data.message, 'success');
                fileInput.value = ''; // clear input
            } else {
                showStatus(data.message || 'Upload failed', 'error');
            }
        } catch (error) {
            console.error(error);
            showStatus('Error uploading file.', 'error');
        }
    }

    uploadMusicBtn.addEventListener('click', () => uploadMedia(musicFile, 'music'));
    uploadHeroBtn.addEventListener('click', () => uploadMedia(heroFile, 'hero'));

    function showStatus(msg, type) {
        uploadStatus.textContent = msg;
        uploadStatus.className = 'p-4 rounded-lg text-sm mt-4 block';

        if (type === 'success') {
            uploadStatus.classList.add('bg-green-100', 'text-green-800');
        } else if (type === 'error') {
            uploadStatus.classList.add('bg-red-100', 'text-red-800');
        } else {
            uploadStatus.classList.add('bg-blue-100', 'text-blue-800');
        }

        setTimeout(() => {
            uploadStatus.classList.add('hidden');
        }, 5000);
    }

    // PDF Download Form Submission via Fetch and Blob
    downloadPdfBtn.addEventListener('click', async () => {
        const headers = getAuthHeaders();
        if (!headers) return;

        const originalHtml = downloadPdfBtn.innerHTML;
        downloadPdfBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Generating...';
        downloadPdfBtn.disabled = true;

        try {
            const response = await fetch('/api/admin/download-pdf', { headers });

            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = 'guestbook_messages.pdf';
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
            } else {
                alert('Failed to generate PDF. Make sure you are logged in.');
            }
        } catch (error) {
            console.error("PDF Download error", error);
            alert('Error downloading PDF.');
        } finally {
            downloadPdfBtn.innerHTML = originalHtml;
            downloadPdfBtn.disabled = false;
        }
    });
});
