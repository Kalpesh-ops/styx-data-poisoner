// Modal functions only - Firebase handled in auth.js
function showModal(modalId) {
    document.getElementById(modalId).classList.remove('hidden');
    document.body.style.overflow = 'hidden';
}

function closeModal(modalId) {
    document.getElementById(modalId).classList.add('hidden');
    document.body.style.overflow = 'auto';
}

// Close modals when clicking outside
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.modal-overlay').forEach(overlay => {
        overlay.addEventListener('click', function() {
            this.parentElement.classList.add('hidden');
            document.body.style.overflow = 'auto';
        });
    });
    
    // Circle interaction for architecture section
    document.querySelectorAll('.venn-circle').forEach(circle => {
        circle.addEventListener('mouseenter', function() {
            this.style.zIndex = '10';
            document.querySelector('.center-logo').style.zIndex = '9';
        });
        
        circle.addEventListener('mouseleave', function() {
            this.style.zIndex = '';
            document.querySelector('.center-logo').style.zIndex = '10';
        });
    });
});