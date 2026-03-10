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

    // Filter & Stat Elements
    const searchInput = document.getElementById('searchInput');
    const dateFilter = document.getElementById('dateFilter');
    const totalResponsesCount = document.getElementById('totalResponsesCount');

    let allMessages = []; // State array to hold all fetched messages

    const uploadMusicBtn = document.getElementById('uploadMusicBtn');
    const uploadHeroBtn = document.getElementById('uploadHeroBtn');
    const musicFile = document.getElementById('musicFile');
    const heroFile = document.getElementById('heroFile');
    const uploadStatus = document.getElementById('uploadStatus');

    const downloadPdfBtn = document.getElementById('downloadPdfBtn');

    // Security Settings Elements
    const saveCredentialsBtn = document.getElementById('saveCredentialsBtn');
    const newAdminUsernameInput = document.getElementById('newAdminUsername');
    const newAdminPasswordInput = document.getElementById('newAdminPassword');
    const masterSecretKeyInput = document.getElementById('masterSecretKey');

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

                allMessages = data.data;
                updateStats();
                applyFilters(); // render messages respecting active filters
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

    refreshBtn.addEventListener('click', () => {
        if (searchInput) searchInput.value = '';
        if (dateFilter) dateFilter.value = '';
        loadDashboard();
    });

    // Update KPIs
    function updateStats() {
        if (totalResponsesCount) {
            totalResponsesCount.textContent = allMessages.length;
        }
    }

    // Filter Logic
    function applyFilters() {
        const term = searchInput ? searchInput.value.toLowerCase() : '';
        const selectedDate = dateFilter ? dateFilter.value : ''; // "YYYY-MM-DD"

        const filtered = allMessages.filter(msg => {
            // Search Match
            const nameMatch = msg.sender_name && msg.sender_name.toLowerCase().includes(term);
            const textMatch = msg.message_text && msg.message_text.toLowerCase().includes(term);
            const matchesSearch = nameMatch || textMatch;

            // Date Match
            let matchesDate = true;
            if (selectedDate) {
                const d = new Date(msg.created_at + 'Z');
                
                // Construct local YYYY-MM-DD for accurate timezone matching to input date
                const year = d.getFullYear();
                const month = String(d.getMonth() + 1).padStart(2, '0');
                const day = String(d.getDate()).padStart(2, '0');
                const localDateStr = `${year}-${month}-${day}`;
                
                matchesDate = localDateStr === selectedDate;
            }

            return matchesSearch && matchesDate;
        });

        renderMessages(filtered);
    }

    if (searchInput) searchInput.addEventListener('input', applyFilters);
    if (dateFilter) dateFilter.addEventListener('change', applyFilters);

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
            if (msg.image_base64) {
                imageHtml = `<img src="${msg.image_base64}" class="h-16 w-32 object-contain bg-white border border-gray-200 rounded cursor-pointer hover:shadow-md transition" onclick="openImageModal('${msg.image_base64}')" alt="Drawing">`;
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
                showToast(data.message, 'success');
                fileInput.value = ''; // clear input
                
                // Refresh previews
                if (type === 'music') {
                    const audio = document.getElementById('currentMusicAudio');
                    if (audio) {
                        audio.src = `/api/media/background_music.mp3?t=${new Date().getTime()}`;
                        audio.load();
                    }
                } else if (type === 'hero') {
                    const img = document.getElementById('currentHeroImage');
                    if (img) {
                        img.src = `/api/media/hero_photo.jpeg?t=${new Date().getTime()}`;
                    }
                }
            } else {
                showToast(data.message || 'Upload failed', 'error');
            }
        } catch (error) {
            console.error(error);
            showToast('Error uploading file.', 'error');
        }
    }

    uploadMusicBtn.addEventListener('click', () => uploadMedia(musicFile, 'music'));
    uploadHeroBtn.addEventListener('click', () => uploadMedia(heroFile, 'hero'));

    // Toast Notification System
    const toastContainer = document.getElementById('toast-container');
    
    function showToast(message, type = 'info') {
        const toast = document.createElement('div');
        
        // Base tailwind classes for the toast card
        toast.className = `flex items-center gap-3 px-4 py-3 bg-white rounded-xl shadow-[0_8px_30px_rgb(0,0,0,0.12)] border transform transition-all duration-400 ease-out translate-x-full opacity-0 pointer-events-auto`;
        
        let icon = 'fa-circle-info';
        let iconColor = 'text-blue-500';
        let borderColor = 'border-blue-100';
        
        if (type === 'success') {
            icon = 'fa-circle-check';
            iconColor = 'text-green-500';
            borderColor = 'border-green-100';
        }
        if (type === 'error') {
            icon = 'fa-circle-exclamation';
            iconColor = 'text-red-500';
            borderColor = 'border-red-100';
        }

        toast.classList.add(borderColor);

        toast.innerHTML = `
            <div class="${iconColor} text-xl shrink-0">
                <i class="fa-solid ${icon}"></i>
            </div>
            <p class="text-gray-700 text-sm font-medium m-0 flex-1">${message}</p>
            <button class="text-gray-400 hover:text-gray-600 transition-colors shrink-0 outline-none ml-2">
                <i class="fa-solid fa-xmark"></i>
            </button>
        `;

        // Add close logic to the X button
        toast.querySelector('button').addEventListener('click', () => {
            toast.classList.remove('translate-x-0', 'opacity-100');
            toast.classList.add('translate-x-full', 'opacity-0');
            setTimeout(() => toast.remove(), 400);
        });

        toastContainer.appendChild(toast);

        // Reflow to enable transition
        toast.offsetHeight;
        
        // Slide in
        toast.classList.remove('translate-x-full', 'opacity-0');
        toast.classList.add('translate-x-0', 'opacity-100');

        setTimeout(() => {
            if (toast.parentElement) {
                // Slide out
                toast.classList.remove('translate-x-0', 'opacity-100');
                toast.classList.add('translate-x-full', 'opacity-0');
                setTimeout(() => toast.remove(), 400);
            }
        }, 4000);
    }

    // Redirect old showStatus calls to showToast
    function showStatus(msg, type) {
        showToast(msg, type);
    }
    
    // Save Credentials Logic
    saveCredentialsBtn.addEventListener('click', async () => {
        const username = newAdminUsernameInput.value.trim();
        const password = newAdminPasswordInput.value.trim();
        const secretKey = masterSecretKeyInput.value.trim();

        if (!username || !password) {
            showToast('Please enter both username and password.', 'error');
            return;
        }

        if (!secretKey) {
            showToast('Master secret key is required.', 'error');
            return;
        }

        const btnOriginalText = saveCredentialsBtn.innerHTML;
        saveCredentialsBtn.disabled = true;
        saveCredentialsBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';

        try {
            const headers = getAuthHeaders() || {};
            headers['Content-Type'] = 'application/json';

            const response = await fetch('/api/admin/update-credentials', {
                method: 'POST',
                headers: headers,
                body: JSON.stringify({
                    username: username,
                    password: password,
                    secret_key: secretKey
                })
            });

            const data = await response.json();

            if (response.ok) {
                showToast('Credentials updated successfully!', 'success');
                
                // Keep the user logged in seamlessly by updating localStorage
                localStorage.setItem('adminUser', username);
                localStorage.setItem('adminPass', password);
                
                // Clear inputs except username to signal success
                newAdminPasswordInput.value = '';
                masterSecretKeyInput.value = '';
            } else {
                showToast(data.message || 'Failed to update credentials', 'error');
            }
        } catch (err) {
            console.error(err);
            showToast('Error updating credentials.', 'error');
        } finally {
            saveCredentialsBtn.disabled = false;
            saveCredentialsBtn.innerHTML = btnOriginalText;
        }
    });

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
