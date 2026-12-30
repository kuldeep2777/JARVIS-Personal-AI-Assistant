
import streamlit as st
import os
import pyttsx3
import json
from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client
from st_copy_button import st_copy_button
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from io import BytesIO
from reportlab.lib.utils import simpleSplit
from streamlit_mic_recorder import speech_to_text


# Load environment variables
load_dotenv()

# Load Streamlit Cloud Secrets
try:
    for key in ["GEMINI_API_KEY", "SUPABASE_URL", "SUPABASE_KEY"]:
        if key in st.secrets:
            os.environ[key] = st.secrets[key]
except Exception:
    pass
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)
def get_user_supabase():

    user_client = create_client(
        SUPABASE_URL,
        SUPABASE_KEY
    )

    user_client.postgrest.auth(
        st.session_state.access_token
    )

    return user_client
# Authentication session

if "user" not in st.session_state:
    st.session_state.user = None
if "user_name" not in st.session_state:
    st.session_state.user_name = ""
if "access_token" not in st.session_state:
    st.session_state.access_token = None

if "refresh_token" not in st.session_state:
    st.session_state.refresh_token = None

if "auth_page" not in st.session_state:
    st.session_state.auth_page = "Login"

api_key = os.getenv("GEMINI_API_KEY")
# Page configuration
st.set_page_config(
    page_title="JARVIS AI Assistant",
    page_icon="🤖",
    layout="wide"
)

# Load custom CSS
if os.path.exists("style.css"):
    with open("style.css", "r", encoding="utf-8") as file:
        st.markdown(
            f"<style>{file.read()}</style>",
            unsafe_allow_html=True
        )

# Initialize Gemini
if not api_key:
    st.error("Gemini API Key not found. Check your .env file.")
    st.stop()

client = genai.Client(api_key=api_key)


# SAVE CHAT TO SUPABASE

def save_chat():

    if not st.session_state.user:
        return

    user_supabase = get_user_supabase()

    chat_data = {
        "user_id": str(st.session_state.user.id),
        "title": (
    " ".join(
        st.session_state.messages[0]["content"].split()
    )[:35]
    if st.session_state.messages
    else "New Chat"
),
        "messages": st.session_state.messages
    }

    try:

        if st.session_state.current_chat_id is None:

            result = user_supabase.table("chats").insert(
                chat_data
            ).execute()

            st.session_state.current_chat_id = result.data[0]["id"]

        else:

            user_supabase.table("chats").update({
                "messages": st.session_state.messages
            }).eq(
                "id", st.session_state.current_chat_id
            ).eq(
                "user_id", str(st.session_state.user.id)
            ).execute()

    except Exception as e:
        st.error(f"Chat save failed: {e}")

# LOAD CHAT HISTORY FROM SUPABASE

def load_chat_history():

    if not st.session_state.user:
        return []

    try:

        user_supabase = get_user_supabase()

        result = (
            user_supabase
            .table("chats")
            .select("id, title, created_at, updated_at")
            .eq(
                "user_id",
                str(st.session_state.user.id)
            )
            .order("updated_at", desc=True)
            .execute()
        )

        return result.data or []

    except Exception as e:

        st.error(f"Could not load chat history: {e}")
        return []

# OPEN SELECTED CHAT

def open_chat(chat_id):

    try:

        user_supabase = get_user_supabase()

        result = (
            user_supabase
            .table("chats")
            .select("id, messages")
            .eq("id", chat_id)
            .eq("user_id", str(st.session_state.user.id))
            .single()
            .execute()
        )

        st.session_state.messages = result.data["messages"]
        st.session_state.current_chat_id = result.data["id"]

    except Exception as e:

        st.error(f"Could not open chat: {e}")

# DELETE CHAT FROM SUPABASE

def delete_chat(chat_id):

    try:

        user_supabase = get_user_supabase()

        user_supabase.table("chats").delete().eq(
            "id", chat_id
        ).eq(
            "user_id", str(st.session_state.user.id)
        ).execute()

        if st.session_state.current_chat_id == chat_id:

            st.session_state.messages = []
            st.session_state.current_chat_id = None

        st.success("Chat deleted successfully!")

    except Exception as e:

        st.error(f"Could not delete chat: {e}")
# RENAME CHAT IN SUPABASE

def rename_chat(chat_id, new_title):

    try:

        new_title = new_title.strip()

        if not new_title:
            st.warning("Chat title cannot be empty.")
            return

        user_supabase = get_user_supabase()

        user_supabase.table("chats").update({
            "title": new_title
        }).eq(
            "id", chat_id
        ).eq(
            "user_id", str(st.session_state.user.id)
        ).execute()

        st.success("Chat renamed successfully!")

    except Exception as e:

        st.error(f"Could not rename chat: {e}")
# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "current_chat_id" not in st.session_state:
    st.session_state.current_chat_id = None    
if "confirm_delete_id" not in st.session_state:
    st.session_state.confirm_delete_id = None

if "renaming_chat_id" not in st.session_state:
    st.session_state.renaming_chat_id = None

# AUTHENTICATION SYSTEM

if not st.session_state.user:

    st.markdown("# 🤖 JARVIS")
    st.markdown("### Your Personal AI Assistant")

    st.divider()

    auth_option = st.radio(
        "Choose an option",
        ["Login", "Create Account"],
        horizontal=True
    )

    if auth_option == "Login":

        st.subheader("Welcome Back!")

        email = st.text_input(
            "Email Address",
            key="login_email"
        )

        password = st.text_input(
            "Password",
            type="password",
            key="login_password"
        )
        
        if st.button("Login", use_container_width=True):

            try:
                result = supabase.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                st.session_state.user = result.user
                st.session_state.user_name = (
    result.user.user_metadata.get("full_name", "")
    or result.user.email.split("@")[0]
)
                st.session_state.access_token = result.session.access_token
                st.session_state.refresh_token = result.session.refresh_token

                st.success("Login successful!")
                st.rerun()

            except Exception as e:
               st.error(f"Login failed: {repr(e)}")

    else:

        st.subheader("Create Your Account")

        name = st.text_input(
            "Your Name",
            key="signup_name"
        )

        email = st.text_input(
            "Email Address",
            key="signup_email"
        )

        password = st.text_input(
            "Create Password",
            type="password",
            key="signup_password"
        )

        confirm_password = st.text_input(
            "Confirm Password",
            type="password",
            key="signup_confirm_password"
        )

        if st.button("Create Account", use_container_width=True):

            if not name or not email or not password:
                st.warning("Please fill all fields.")

            elif len(password) < 8:
                st.warning("Password must be at least 8 characters.")

            elif password != confirm_password:
                st.error("Passwords do not match.")

            else:
                try:
                    result = supabase.auth.sign_up({
                        "email": email,
                        "password": password,
                        "options": {
                            "data": {"full_name": name}
                        }
                    })

                    st.success(
                        "Account created! Please verify your email."
                    )

                except Exception as e:
                    st.error(f"Signup failed: {e}")

    st.stop()


# Sidebar
with st.sidebar:

    st.markdown("# 🤖 JARVIS")

    st.markdown(
        '<p class="jarvis-status">● SYSTEM ONLINE</p>',
        unsafe_allow_html=True
    )

    st.divider()

    
    # USER PROFILE

    st.subheader("👤 My Profile")

    st.markdown(
        f"### {st.session_state.user_name}"
    )

    st.caption(
        f"📧 {st.session_state.user.email}"
    )

    st.divider()

    st.caption("Account Status: 🟢 Active")


    if st.button("🚪 Logout", use_container_width=True):

        try:
            supabase.auth.sign_out()
        except Exception:
            pass

        st.session_state.user = None
        st.session_state.messages = []
        st.session_state.pending_prompt = None

        st.rerun()

    st.divider()

    if st.button("＋ New Chat", use_container_width=True):

        st.session_state.messages = []
        st.session_state.pending_prompt = None
        st.session_state.current_chat_id = None

        st.rerun()

    # CLEAR CURRENT CHAT

    if st.button("🧹 Clear Current Chat", use_container_width=True):

        st.session_state.messages = []
        st.session_state.pending_prompt = None
        st.session_state.current_chat_id = None

        st.rerun()

    st.divider()

    st.subheader("💬 Chat History")
    # SEARCH CHAT HISTORY

    search_chat = st.text_input(
        "🔍 Search chats",
        placeholder="Search by chat title..."
    )
    st.write(
        f"Messages: {len(st.session_state.messages)}"
    )

    st.caption("Current conversation")

   
    
    
    # Load saved chats
    chat_history = load_chat_history()
    # FILTER CHAT HISTORY

    if search_chat:

        chat_history = [
            chat for chat in chat_history
            if search_chat.lower() in chat["title"].lower()
        ]
    st.caption("Your saved conversations")

    if chat_history:

        st.caption("Previous Conversations")

        for chat in chat_history:

            st.caption(
                f"🕒 Updated: {chat['updated_at'][:16].replace('T', ' ')}"
            )

            col1, col2, col3 = st.columns([3, 1, 1])

            with col1:

                if st.button(
                    f"💬 {chat['title']}",
                    key=f"history_{chat['id']}",
                    use_container_width=True
                ):

                    open_chat(chat["id"])
                    st.rerun()

            with col2:

                if st.button(
                    "✏️",
                    key=f"rename_{chat['id']}",
                    help="Rename chat"
                ):

                    st.session_state.renaming_chat_id = chat["id"]
                    st.rerun()

            if st.session_state.renaming_chat_id == chat["id"]:

                new_title = st.text_input(
                    "Enter new chat title",
                    value=chat["title"],
                    key=f"rename_input_{chat['id']}"
                )

                if st.button("💾 Save", key=f"save_rename_{chat['id']}"):

                    rename_chat(chat["id"], new_title)

                    st.session_state.renaming_chat_id = None

                    st.rerun()

                if st.button("❌ Cancel", key=f"cancel_rename_{chat['id']}"):

                    st.session_state.renaming_chat_id = None

                    st.rerun()

            with col3:

                if st.button(
                    "🗑️",
                    key=f"delete_{chat['id']}"
                ):

                    st.session_state.confirm_delete_id = chat["id"]
                    st.rerun()
    else:
        st.caption("No previous chats yet.")

    # DELETE CONFIRMATION
    if st.session_state.confirm_delete_id is not None:

        st.warning("Are you sure you want to delete this chat?")

        confirm_col1, confirm_col2 = st.columns(2)

        with confirm_col1:

            if st.button("Yes, Delete", key="confirm_delete"):

                delete_chat(st.session_state.confirm_delete_id)
                st.session_state.confirm_delete_id = None
                st.rerun()

        with confirm_col2:

            if st.button("Cancel", key="cancel_delete"):

                st.session_state.confirm_delete_id = None
                st.rerun()

    st.divider()

    st.caption("JARVIS AI Assistant")
    st.caption("Powered by Google Gemini")
   # TEXT TO SPEECH - BROWSER BASED
def speak_text(text):
    safe_text = json.dumps(text)

    speech_html = f"""
    <script>
        const text = {safe_text};
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "en-US";
        utterance.rate = 1;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
    </script>
    """

    st.components.v1.html(
        speech_html,
        height=0
    )
# GENERATE CHAT PDF

def generate_chat_pdf(messages):

    buffer = BytesIO()

    pdf = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    y = height - 50

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(40, y, "JARVIS - Chat Conversation")

    y -= 40

    for message in messages:

        role = message["role"].capitalize()
        content = message["content"]

        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(40, y, role + ":")

        y -= 20

        pdf.setFont("Helvetica", 10)

        lines = []

        for paragraph in content.split("\n"):
            wrapped = simpleSplit(
                paragraph,
                "Helvetica",
                10,
                width - 80
            )
            lines.extend(wrapped if wrapped else [""])

        for line in lines:

            if y < 50:
                pdf.showPage()
                y = height - 50
                pdf.setFont("Helvetica", 10)

            pdf.drawString(40, y, line)

            y -= 15

        y -= 15

    pdf.save()

    buffer.seek(0)

    return buffer.getvalue()
# DOWNLOAD CHAT AS PDF

if st.session_state.messages:

    pdf_data = generate_chat_pdf(
        st.session_state.messages
    )

    st.download_button(
        label="📄 Download Chat as PDF",
        data=pdf_data,
        file_name="JARVIS_Chat.pdf",
        mime="application/pdf",
        use_container_width=True
    )




# JARVIS MAIN DASHBOARD

st.markdown("# 🤖 JARVIS")
st.markdown("### Your Personal AI Assistant")
st.caption("How can I help you today?")

col1, col2, col3 = st.columns(3)

with col1:
    if st.button("📚 Learning", use_container_width=True):
        st.session_state.pending_prompt = "Help me with learning and studies."
        st.rerun()

with col2:
    if st.button("💻 Coding", use_container_width=True):
        st.session_state.pending_prompt = "Help me with coding and programming."
        st.rerun()

with col3:
    if st.button("💡 Ideas", use_container_width=True):
        st.session_state.pending_prompt = "Give me some creative ideas."
        st.rerun()

st.divider()

# VOICE INPUT STATE

if "voice_widget_id" not in st.session_state:
    st.session_state.voice_widget_id = 0

# VOICE INPUT

voice_text = speech_to_text(
    language="hi-IN",
    start_prompt="🎤 Start Voice Input",
    stop_prompt="⏹️ Stop Recording",
    just_once=True,
    key=f"jarvis_voice_input_{st.session_state.voice_widget_id}"
)

# CHAT INPUT

user_input = st.chat_input("Message JARVIS...")

# PROCESS VOICE INPUT

if voice_text:
    st.session_state.voice_widget_id += 1
    user_input = voice_text

# QUICK ACTION PROMPTS

if st.session_state.pending_prompt:
    user_input = st.session_state.pending_prompt
    st.session_state.pending_prompt = None

# GENERATE RESPONSE

if user_input:

    st.session_state.messages.append({
        "role": "user",
        "content": user_input
    })

    
    with st.spinner("JARVIS is thinking..."):

            try:

                conversation = []

                for message in st.session_state.messages:

                    role = (
                        "user"
                        if message["role"] == "user"
                        else "model"
                    )

                    conversation.append({
                        "role": role,
                        "parts": [{"text": message["content"]}]
                    })

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=conversation,
                    config=types.GenerateContentConfig(
                        system_instruction="""
                        You are JARVIS, a smart personal AI assistant.

                        Your personality:
                        - Be intelligent, polite and friendly.
                        - Understand Hindi, English and Hinglish.
                        - Reply in the language used by the user.
                        - Give clear and accurate answers.
                        - Help with coding, learning and daily tasks.
                        - Remember the current conversation context.
                        - Be professional and conversational.
                        - Never claim an action was completed
                          unless it actually was.
                        """
                    )
                )

                answer = response.text

                if not answer:
                    answer = "Sorry, I could not generate a response."

                

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer
                })

                save_chat()

            except Exception as e:
                st.error(f"JARVIS Error: {e}")

# DISPLAY CONVERSATION

st.divider()

for message_index, message in enumerate(st.session_state.messages):

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if message["role"] == "assistant":

            copied = st_copy_button(
                text=message["content"],
                before_copy_label="📋 Copy Answer",
                after_copy_label="✅ Copied!",
                key=f"copy_answer_{message_index}"
            )

            if copied is True:
                st.toast("Answer copied successfully!")

            elif copied is False:
                st.warning("Copy failed. Please try again.")

                       
            
            

            # BROWSER TEXT TO SPEECH

            speech_text = json.dumps(message["content"], ensure_ascii=False)
            button_id = f"listenBtn_{message_index}"

            speech_html = f"""
            <button id="{button_id}"
                style="
                    background: #10243c;
                    color: white;
                    border: 1px solid #00bfff;
                    padding: 10px 18px;
                    border-radius: 8px;
                    cursor: pointer;
                    font-size: 14px;
                ">
                🔊 Listen to Answer
            </button>

            <script>
            const btn = document.getElementById("{button_id}");

            if (btn) {{
                btn.onclick = function() {{
                    const synth = window.speechSynthesis;

                    if (!synth) {{
                        btn.innerText = "Speech not supported";
                        return;
                    }}

                    synth.cancel();

                    const text = {speech_text};
                    const voices = synth.getVoices();

                    const voice = voices.find(v =>
                        v.lang.toLowerCase().startsWith("en")
                    );

                    const words = text.split(/\\s+/);
                    const chunks = [];
                    let current = "";

                    words.forEach(word => {{
                        if ((current + " " + word).length > 180 && current) {{
                            chunks.push(current);
                            current = word;
                        }} else {{
                            current += (current ? " " : "") + word;
                        }}
                    }});

                    if (current) chunks.push(current);

                    btn.innerText = "🔊 Playing...";

                    chunks.forEach((chunk, i) => {{
                        const utterance = new SpeechSynthesisUtterance(chunk);
                        utterance.lang = "en-US";
                        utterance.rate = 0.9;
                        utterance.volume = 1;

                        if (voice) utterance.voice = voice;

                        utterance.onend = () => {{
                            if (i === chunks.length - 1) {{
                                btn.innerText = "🔊 Listen to Answer";
                                console.log("Full answer completed");
                            }}
                        }};

                        utterance.onerror = (event) => {{
                            console.error("TTS Error:", event.error);
                            btn.innerText = "⚠️ Audio Error";
                        }};

                        synth.speak(utterance);
                    }});
                }};
            }}
            </script>
            """

            st.components.v1.html(speech_html, height=55)
