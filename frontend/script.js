// Wait for DOM to load
document.addEventListener('DOMContentLoaded', () => {

    // --- Prevent Browser Caching for Media ---
    const dynamicHero = document.getElementById('dynamicHero');
    if (dynamicHero) {
        dynamicHero.src = `/api/media/hero_photo.jpeg?t=${new Date().getTime()}`;
    }

    // --- Typewriter Effect ---
    const typeWriter = (elementId, text, speed, delay) => {
        const element = document.getElementById(elementId);
        if (!element) return;

        setTimeout(() => {
            let i = 0;
            element.innerHTML = '';
            const typing = setInterval(() => {
                if (i < text.length) {
                    element.innerHTML += text.charAt(i);
                    i++;
                } else {
                    clearInterval(typing);
                }
            }, speed);
        }, delay);
    };

    // Trigger typewriter for names with a slight delay so it happens after the fade-in
    typeWriter('kareemName', 'Kareem', 150, 400);
    typeWriter('nouranName', 'Nouran', 150, 1200); // Starts after Kareem finishes

    // --- Audio Control ---
    const bgMusic = document.getElementById('bgMusic');
    const musicToggleBtn = document.getElementById('musicToggleBtn');
    let isPlaying = false;
    let interactionTriggered = false;

    if (musicToggleBtn && bgMusic) {
        // Fix caching issue by reloading the audio with a timestamp
        const source = bgMusic.querySelector('source');
        if (source) {
            source.src = `/api/media/background_music.mp3?t=${new Date().getTime()}`;
            bgMusic.load();
        }

        const setPlayingState = () => {
            isPlaying = true;
            musicToggleBtn.innerHTML = '<i class="fa-solid fa-volume-high text-xl"></i>';
        };

        const setMutedState = () => {
            isPlaying = false;
            musicToggleBtn.innerHTML = '<i class="fa-solid fa-volume-xmark text-xl"></i>';
        };

        // Attempt autoplay explicitly to catch the promise rejection
        const playPromise = bgMusic.play();
        
        if (playPromise !== undefined) {
            playPromise.then(() => {
                // Autoplay succeeded natively
                setPlayingState();
                interactionTriggered = true;
            }).catch(error => {
                // Autoplay blocked by browser. We wait for user interaction.
                console.log("Autoplay blocked. Awaiting user interaction...");
                setMutedState();
                
                const playOnInteraction = () => {
                    if (!interactionTriggered && !isPlaying) {
                        bgMusic.play().then(() => {
                            setPlayingState();
                            interactionTriggered = true;
                            // Clean up listeners
                            ['click', 'touchstart', 'scroll'].forEach(evt => {
                                document.removeEventListener(evt, playOnInteraction);
                            });
                        }).catch(e => console.log("Interaction play failed:", e));
                    }
                };

                // Add invisible listeners to start music as soon as they engage with the page
                ['click', 'touchstart', 'scroll'].forEach(evt => {
                    document.addEventListener(evt, playOnInteraction, { once: true });
                });
            });
        }

        musicToggleBtn.addEventListener('click', (e) => {
            // Stop event bubbling so we don't accidentally re-trigger the interaction listener
            e.stopPropagation(); 
            if (isPlaying) {
                bgMusic.pause();
                setMutedState();
                interactionTriggered = true; // They manually interacted, disable auto-trigger
            } else {
                bgMusic.play().then(() => {
                    setPlayingState();
                    interactionTriggered = true;
                }).catch(e => console.log("Audio play failed on click:", e));
            }
        });
    }

    // --- Scroll Animations ---
    const revealElements = document.querySelectorAll('.reveal');

    const revealOptions = {
        threshold: 0.15,
        rootMargin: "0px 0px -50px 0px"
    };

    const revealOnScroll = new IntersectionObserver(function (entries, observer) {
        entries.forEach(entry => {
            if (!entry.isIntersecting) {
                return;
            } else {
                entry.target.classList.add('active');
                observer.unobserve(entry.target);
            }
        });
    }, revealOptions);

    revealElements.forEach(el => revealOnScroll.observe(el));


    // Target date: March 21, 2026 20:00:00 (8 PM)
    const targetDate = new Date('March 21, 2026 20:00:00').getTime();

    const elements = {
        days: document.getElementById('days'),
        hours: document.getElementById('hours'),
        minutes: document.getElementById('minutes'),
        seconds: document.getElementById('seconds')
    };

    function updateCountdown() {
        const now = new Date().getTime();
        const distance = targetDate - now;

        if (distance < 0) {
            clearInterval(countdownInterval);
            elements.days.innerText = "00";
            elements.hours.innerText = "00";
            elements.minutes.innerText = "00";
            elements.seconds.innerText = "00";
            return;
        }

        // Time calculations for days, hours, minutes and seconds
        const days = Math.floor(distance / (1000 * 60 * 60 * 24));
        const hours = Math.floor((distance % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
        const minutes = Math.floor((distance % (1000 * 60 * 60)) / (1000 * 60));
        const seconds = Math.floor((distance % (1000 * 60)) / 1000);

        elements.days.innerText = days.toString().padStart(2, '0');
        elements.hours.innerText = hours.toString().padStart(2, '0');
        elements.minutes.innerText = minutes.toString().padStart(2, '0');
        elements.seconds.innerText = seconds.toString().padStart(2, '0');
    }

    // Initial call and interval setup
    updateCountdown();
    const countdownInterval = setInterval(updateCountdown, 1000);


    // --- Canvas Drawing Logic ---
    const canvas = document.getElementById('drawingCanvas');
    const ctx = canvas.getContext('2d');

    // Set initial configuration
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 4;
    ctx.strokeStyle = '#4A3B38'; // Default text color

    // Fill canvas with white initially (so saving to image doesn't have transparent background)
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    let isDrawing = false;
    let lastX = 0;
    let lastY = 0;

    // Make canvas display at proper CSS size but internally at 800x400
    // Fix coordinates based on display size vs internal size
    function getMousePos(canvas, evt) {
        var rect = canvas.getBoundingClientRect();
        var scaleX = canvas.width / rect.width;
        var scaleY = canvas.height / rect.height;
        return {
            x: (evt.clientX - rect.left) * scaleX,
            y: (evt.clientY - rect.top) * scaleY
        };
    }

    function draw(e) {
        if (!isDrawing) return;
        e.preventDefault();

        const pos = e.type.includes('touch') ?
            getTouchPos(canvas, e) :
            getMousePos(canvas, e);

        ctx.beginPath();
        ctx.moveTo(lastX, lastY);
        ctx.lineTo(pos.x, pos.y);
        ctx.stroke();

        [lastX, lastY] = [pos.x, pos.y];
    }

    function startDrawing(e) {
        isDrawing = true;
        const pos = e.type.includes('touch') ?
            getTouchPos(canvas, e) :
            getMousePos(canvas, e);
        [lastX, lastY] = [pos.x, pos.y];
    }

    function stopDrawing() {
        isDrawing = false;
        ctx.beginPath(); // Reset path to prevent connecting strokes
    }

    // Touch support
    function getTouchPos(canvas, evt) {
        var rect = canvas.getBoundingClientRect();
        var scaleX = canvas.width / rect.width;
        var scaleY = canvas.height / rect.height;
        return {
            x: (evt.touches[0].clientX - rect.left) * scaleX,
            y: (evt.touches[0].clientY - rect.top) * scaleY
        };
    }

    canvas.addEventListener('mousedown', startDrawing);
    canvas.addEventListener('mousemove', draw);
    canvas.addEventListener('mouseup', stopDrawing);
    canvas.addEventListener('mouseout', stopDrawing);

    canvas.addEventListener('touchstart', startDrawing, { passive: false });
    canvas.addEventListener('touchmove', draw, { passive: false });
    canvas.addEventListener('touchend', stopDrawing);

    // --- Canvas Controls ---
    const colorBtns = document.querySelectorAll('.color-btn');
    const clearBtn = document.getElementById('clearBtn');

    colorBtns.forEach(btn => {
        btn.addEventListener('click', (e) => {
            // Remove active class from all
            colorBtns.forEach(b => b.classList.remove('active'));
            // Add to clicked
            e.target.classList.add('active');
            // Change color
            ctx.strokeStyle = e.target.getAttribute('data-color');
        });
    });

    clearBtn.addEventListener('click', () => {
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
    });


    // --- Submit Logic (API Integration) ---
    const saveBtn = document.getElementById('saveBtn');
    const guestMessage = document.getElementById('guestMessage');
    const guestName = document.getElementById('guestName');
    const statusMessage = document.getElementById('statusMessage');

    const successModal = document.getElementById('successModal');
    const closeModalBtn = document.getElementById('closeModalBtn');
    const modalDoneBtn = document.getElementById('modalDoneBtn');

    // Modal close logic
    const closeModal = () => {
        successModal.classList.remove('opacity-100', 'pointer-events-auto');
        successModal.classList.add('opacity-0', 'pointer-events-none');
        successModal.children[0].classList.remove('scale-100');
        successModal.children[0].classList.add('scale-95');
    };

    if (closeModalBtn) closeModalBtn.addEventListener('click', closeModal);
    if (modalDoneBtn) modalDoneBtn.addEventListener('click', closeModal);

    saveBtn.addEventListener('click', async () => {
        const messageText = guestMessage.value.trim();
        const nameText = guestName ? guestName.value.trim() : '';

        // Check if anything was written
        if (messageText === '' && nameText === '') {
            showStatus('Please write your name and a message before sending.', 'error');
            return;
        }

        const fullMessage = nameText ? `From: ${nameText}\n\n${messageText}` : messageText;

        // Get canvas image as base64
        const imageDataUrl = canvas.toDataURL('image/png');

        saveBtn.disabled = true;
        saveBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Sending...';
        showStatus('Sending your greeting...', 'success');

        try {
            // Frontend and backend are served together now on PythonAnywhere
            const response = await fetch('/api/save-greeting', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    message: fullMessage,
                    image: imageDataUrl
                })
            });

            if (response.ok) {
                statusMessage.classList.add('hidden'); // hide standard success message

                // Show Success Modal
                if (successModal) {
                    successModal.classList.remove('opacity-0', 'pointer-events-none');
                    successModal.classList.add('opacity-100', 'pointer-events-auto');
                    successModal.children[0].classList.remove('scale-95');
                    successModal.children[0].classList.add('scale-100');
                }

                // Optional: clear form
                guestMessage.value = '';
                if (guestName) guestName.value = '';
                clearBtn.click();
            } else {
                throw new Error('Server returned an error');
            }
        } catch (error) {
            console.error('Error sending greeting:', error);
            showStatus('Failed to send greeting. Please try again.', 'error');
        } finally {
            saveBtn.disabled = false;
            saveBtn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Send Greeting';
        }
    });

    function showStatus(text, type) {
        statusMessage.textContent = text;
        statusMessage.className = `status-message ${type}`;
        statusMessage.classList.remove('hidden');

        // Hide after 5 seconds
        setTimeout(() => {
            statusMessage.classList.add('hidden');
        }, 5000);
    }
});
