
const messagesDiv = document.getElementById("messages");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const newChatBtn = document.getElementById("newChatBtn");
const chatHistory = document.getElementById("chatHistory");

let currentConversationId = null;


// ----------------------------------
// DISPLAY MESSAGE
// ----------------------------------

function addMessage(role, content) {
    const welcome = document.getElementById("welcome");

    if (welcome) welcome.remove();

    const message = document.createElement("div");
    message.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = role === "user" ? "U" : "✦";

    const messageContent = document.createElement("div");
    messageContent.className = "message-content";
    messageContent.textContent = content;

    message.appendChild(avatar);
    message.appendChild(messageContent);

    messagesDiv.appendChild(message);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;

    return message;
}


// ----------------------------------
// LOADING MESSAGE
// ----------------------------------

function showLoading() {
    return addMessage("assistant", "Thinking...");
}


// ----------------------------------
// LOAD CHAT HISTORY
// ----------------------------------

async function loadChatHistory() {
    try {
        const response = await fetch("/conversations");

        if (!response.ok) {
            throw new Error("Unable to load chat history");
        }

        const data = await response.json();

        chatHistory.innerHTML = "";

        data.conversations.forEach(conversation => {
            const item = document.createElement("div");

            item.className = "history-item";
            item.textContent = conversation.title;
            item.title = conversation.title;

            item.addEventListener("click", () => {
                openConversation(conversation.conversation_id);
            });

            chatHistory.appendChild(item);
        });

    } catch (error) {
        console.error("History error:", error);
    }
}


// ----------------------------------
// OPEN EXISTING CONVERSATION
// ----------------------------------

async function openConversation(conversationId) {
    try {
        const response = await fetch(
            `/conversations/${conversationId}`
        );

        if (!response.ok) {
            throw new Error("Could not open conversation");
        }

        const data = await response.json();

        currentConversationId = conversationId;

        messagesDiv.innerHTML = "";

        data.messages.forEach(message => {
            addMessage(message.role, message.content);
        });

        messageInput.focus();

    } catch (error) {
        alert(error.message);
    }
}


// ----------------------------------
// CREATE NEW CONVERSATION
// ----------------------------------

async function createConversation() {
    const response = await fetch("/conversations", {
        method: "POST"
    });

    if (!response.ok) {
        throw new Error("Could not create conversation");
    }

    const data = await response.json();

    currentConversationId = data.conversation_id;

    return currentConversationId;
}


// ----------------------------------
// SEND MESSAGE WITH STREAMING
// ----------------------------------

chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const content = messageInput.value.trim();

    if (!content) return;

    messageInput.value = "";
    messageInput.style.height = "auto";

    sendBtn.disabled = true;

    addMessage("user", content);

    const loadingMessage = showLoading();

    try {
        // Create conversation if required
        if (!currentConversationId) {
            await createConversation();
        }

        // Call streaming API
        const response = await fetch(
            `/chat/${currentConversationId}/stream`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    content: content
                })
            }
        );

        if (!response.ok) {
            throw new Error("AI response failed");
        }

        if (!response.body) {
            throw new Error("Streaming is not supported");
        }

        // Remove loading message
        loadingMessage.remove();

        // Create empty assistant message
        const assistantMessage = addMessage("assistant", "");

        const messageContent =
            assistantMessage.querySelector(".message-content");

        // Read response stream
        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        while (true) {
            const { value, done } = await reader.read();

            if (done) break;

            const chunk = decoder.decode(value, {
                stream: true
            });

            messageContent.textContent += chunk;

            messagesDiv.scrollTop = messagesDiv.scrollHeight;
        }

        // Decode remaining data
        messageContent.textContent += decoder.decode();

        // Refresh conversation history
        await loadChatHistory();

    } catch (error) {
        loadingMessage.remove();

        addMessage(
            "assistant",
            "Sorry, something went wrong: " + error.message
        );

        console.error("Chat error:", error);

    } finally {
        sendBtn.disabled = false;
        messageInput.focus();
    }
});


// ----------------------------------
// START NEW CHAT
// ----------------------------------

newChatBtn.addEventListener("click", () => {
    currentConversationId = null;

    messagesDiv.innerHTML = `
        <div id="welcome" class="welcome">
            <div class="welcome-icon">✦</div>
            <h1>Welcome to ChatbotX</h1>
            <p>Your AI assistant. What would you like to explore today?</p>
        </div>
    `;

    messageInput.focus();
});


// ----------------------------------
// AUTO RESIZE TEXTAREA
// ----------------------------------

messageInput.addEventListener("input", () => {
    messageInput.style.height = "auto";

    messageInput.style.height =
        Math.min(messageInput.scrollHeight, 150) + "px";
});


// ----------------------------------
// ENTER TO SEND MESSAGE
// ----------------------------------

messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();

        chatForm.requestSubmit();
    }
});


// ----------------------------------
// LOAD HISTORY ON PAGE START
// ----------------------------------

loadChatHistory();
