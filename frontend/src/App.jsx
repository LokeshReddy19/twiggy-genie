import VoiceInput from "./components/VoiceInput";
import VoiceReply from "./components/VoiceReply";
import { streamSSE } from "./stream";
import {
  useState,
  useEffect,
  useRef,
  useCallback,
} from "react";

import {
  Alert,
  AppBar,
  Avatar,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  IconButton,
  Paper,
  Stack,
  TextField,
  Toolbar,
  Typography,
} from "@mui/material";

import AutoAwesomeIcon from
  "@mui/icons-material/AutoAwesome";

import SendIcon from
  "@mui/icons-material/Send";

import PersonIcon from
  "@mui/icons-material/Person";

import LogoutIcon from
  "@mui/icons-material/Logout";

import AddIcon from
  "@mui/icons-material/Add";

import HistoryIcon from
  "@mui/icons-material/History";

import Auth from "./components/Auth";
import ProfileFields from "./components/ProfileFields";
import CartPanel from "./components/CartPanel";

import api from "./api";
import "./App.css";

const currency = (amount) =>
  `₹${Number(amount || 0).toFixed(2)}`;

const suggestions = [
  "Order spicy veg food under ₹300",
  "Suggest something based on my usual meals",
  "Suggest Jain-friendly food",
  "What did I order previously?",
];

function App() {
  const [token, setToken] = useState(
    sessionStorage.getItem("token")
  );

  const [profile, setProfile] = useState(null);

  const [cart, setCart] = useState(null);

  const [messages, setMessages] = useState([]);

  const [message, setMessage] = useState("");

  const [sessionId, setSessionId] = useState(null);

  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState("");
  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  const [preview, setPreview] = useState(null);

  const [order, setOrder] = useState(null);

  const [profileOpen, setProfileOpen] = useState(false);

  const [editedProfile, setEditedProfile] =
    useState(null);

  const [orderHistory, setOrderHistory] =
    useState([]);

  const [historyOpen, setHistoryOpen] =
    useState(false);

  const chatStream = useRef(null);
  useEffect(() => () => chatStream.current?.abort(), []);
  const chatEndRef = useRef(null);

  // ---------------- AUTHENTICATION ----------------

  const handleLogin = (newToken) => {
    sessionStorage.setItem("token", newToken);
    setToken(newToken);
  };

  const handleLogout = () => {
    chatStream.current?.abort();
    setLoading(false);
    window.speechSynthesis?.cancel();
    setMessage("");
    setVoiceBusy(false);
    setVoiceNotice("");
    sessionStorage.removeItem("token");

    setToken(null);
    setProfile(null);
    setEditedProfile(null);
    setMessages([]);
    setCart(null);
    setSessionId(null);
    setPreview(null);
    setOrder(null);
    setOrderHistory([]);
    setHistoryOpen(false);
    setProfileOpen(false);
    setError("");
  };

  // ---------------- PROFILE AND CART ----------------

  const fetchProfile = useCallback(async () => {
    const response = await api.get("/api/profile");

    if (sessionStorage.getItem("token") === token) setProfile(response.data);
  }, [token]);

  const fetchCart = useCallback(async () => {
    try {
      const response = await api.get("/api/cart");

      if (sessionStorage.getItem("token") === token) setCart(response.data);

    } catch {
      setError("Unable to refresh the cart.");
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;

    const initialize = async () => {
      try {
        await fetchProfile();
        await fetchCart();

      } catch (err) {
        if (sessionStorage.getItem("token") !== token) return;
        if (err.response?.status === 401) {
          handleLogout();
        } else {
          setError("Unable to load your profile.");
        }
      }
    };

    initialize();
  }, [token, fetchProfile, fetchCart]);

  // ---------------- AUTOMATIC SCROLLING ----------------

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading, preview, order]);

  // ---------------- SEND MESSAGE ----------------

  const sendMessage = async (customMessage) => {
    const text = (
      customMessage || message
    ).trim();

    if (!text || loading || voiceBusy || chatStream.current) return;
    setVoiceNotice("");
    window.speechSynthesis?.cancel();

    const controller = new AbortController();
    chatStream.current = controller;
    const id = crypto.randomUUID();
    const update = (change) => setMessages(old =>
      old.map(item => item.id === id ? change(item) : item)
    );
    setError("");
    setMessage("");
    setLoading(true);
    setPreview(null);
    setMessages(old => [
      ...old,
      { role: "user", content: text },
      { role: "assistant", id, content: "", streaming: true, toolCalls: [] },
    ]);

    try {
      await streamSSE("/api/chat/stream", {
        token,
        signal: controller.signal,
        body: { message: text, session_id: sessionId },
        async onEvent(event, data) {
          switch (event) {
            case "session":
              setSessionId(data.session_id);
              break;
            case "draft_reset":
              update(item => ({ ...item, content: "" }));
              break;
            case "delta":
              update(item => ({ ...item, content: item.content + data.text }));
              break;
            case "tool_start":
              update(item => ({
                ...item, toolCalls: [...item.toolCalls, { ...data, running: true }],
              }));
              break;
            case "tool_end":
              update(item => ({
                ...item, toolCalls: item.toolCalls.map(tool =>
                  tool.call_id === data.call_id ? data : tool),
              }));
              if (data.success && ["add_to_cart", "update_cart_item", "remove_from_cart",
                  "clear_cart", "swap_cart_item", "place_order"].includes(data.tool)) await fetchCart();
              break;
            case "done":
              setSessionId(data.session_id);
              update(item => ({
                ...item, streaming: false, content: data.answer, toolCalls: data.tool_calls,
              }));
              if (data.awaiting_confirmation) setPreview(data.preview);
              if (data.order) setOrder(data.order);
              break;
          }
        },
      });
    } catch (err) {
      if (err.status === 401) return handleLogout();
      if (!controller.signal.aborted) {
        update(item => ({
          ...item, streaming: false,
          content: err.status === 429 ? err.message : "Connection interrupted. Check your cart or order history before retrying.",
          toolCalls: item.toolCalls.map(tool => tool.running
            ? { ...tool, running: false, interrupted: true } : tool),
        }));
      }
    } finally {
      if (!controller.signal.aborted) {
        await fetchCart();
        setLoading(false);
      }
      chatStream.current = null;
    }
  };

  // ---------------- NEW CONVERSATION ----------------

  const newChat = () => {
    window.speechSynthesis?.cancel();
    setMessage("");
    setVoiceNotice("");
    setMessages([]);
    setSessionId(null);
    setPreview(null);
    setError("");
  };

  // ---------------- PROFILE MANAGEMENT ----------------

  const openProfile = () => {
    setEditedProfile({
      city: profile.city,
      address: profile.address,
      diet: profile.diet,
      allergens: profile.allergens.join(", "),
      budget: profile.budget,
      lat: profile.lat,
      lng: profile.lng,
    });

    setProfileOpen(true);
  };

  const saveProfile = async () => {
    try {
      await api.put("/api/profile", {
        ...editedProfile,

        budget: Number(editedProfile.budget),

        allergens: editedProfile.allergens
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
      });

      await fetchProfile();

      await fetchCart();

      setProfileOpen(false);
      setPreview(null);
      setSessionId(null);
      setMessages([]);

    } catch {
      setError("Unable to update profile.");
    }
  };

  // ---------------- ORDER HISTORY ----------------

  const fetchOrderHistory = async () => {
    try {
      const response = await api.get(
        "/api/orders/history"
      );

      if (sessionStorage.getItem("token") !== token) return;
      setOrderHistory(
        response.data.orders || []
      );

      setHistoryOpen(true);

    } catch {
      setError("Unable to retrieve previous orders.");
    }
  };

  // ---------------- ORDER TRACKING ----------------

  const [trackingAttempt, setTrackingAttempt] = useState(0);
  const orderId = order?.order_id;
  useEffect(() => {
    if (!orderId || !token) return;
    const controller = new AbortController();
    const notifications = {
      PLACED: "Your order has been placed.",
      ACCEPTED: "The restaurant accepted your order.",
      PREPARING: "Your food is being prepared.",
      OUT_FOR_DELIVERY: "Your order is out for delivery.",
      DELIVERED: "Your order has been delivered.",
      CANCELLED: "Your order has been cancelled.",
    };
    let previous;
    streamSSE("/api/orders/" + encodeURIComponent(orderId) + "/events", {
      token,
      signal: controller.signal,
      onEvent(event, data) {
        if (event !== "status") return;
        setOrder(data);
        if (previous && previous !== data.status && notifications[data.status]) {
          setMessages(old => [...old, {
            role: "assistant", content: notifications[data.status],
          }]);
        }
        previous = data.status;
      },
    }).catch(() => {
      if (!controller.signal.aborted) setError("Order tracking interrupted. Check order history.");
    });
    return () => controller.abort();
  }, [orderId, token, trackingAttempt]);

  const cancelOrder = async () => {
    if (!orderId || loading) return;
    setLoading(true);
    try {
      const { data } = await api.post("/api/orders/" + encodeURIComponent(orderId) + "/cancel");
      setOrder(old => old?.order_id === orderId ? { ...old, ...data, can_cancel: false } : old);
    } catch {
      setError("Cancellation was not confirmed. Check your order history.");
    } finally {
      setLoading(false);
    }
  };

  // ---------------- LOGIN SCREEN ----------------

  if (!token) {
    return <Auth onLogin={handleLogin} />;
  }

  return (
    <Box className="app-container">

      {/* NAVIGATION BAR */}

      <AppBar
        position="static"
        color="inherit"
        elevation={0}
        className="navbar"
      >
        <Toolbar>
          <AutoAwesomeIcon
            color="primary"
            sx={{ mr: 2 }}
          />

          <Typography
            variant="h5"
            fontWeight={800}
            sx={{ flexGrow: 1 }}
          >
            Twiggy Genie
          </Typography>

          <Chip
            label={profile?.city || "Loading"}
            sx={{ mr: 2 }}
          />

          <IconButton
            title="Order history"
            onClick={fetchOrderHistory}
          >
            <HistoryIcon />
          </IconButton>

          <IconButton
            title="Edit profile"
            disabled={!profile || loading || voiceBusy}
            onClick={openProfile}
          >
            <PersonIcon />
          </IconButton>

          <IconButton
            title="Logout"
            onClick={handleLogout}
            disabled={loading}
          >
            <LogoutIcon />
          </IconButton>
        </Toolbar>
      </AppBar>

      <Box className="main-layout">

        {/* SIDEBAR */}

        <Box className="sidebar">
          <Button
            fullWidth
            variant="contained"
            startIcon={<AddIcon />}
            onClick={newChat}
            disabled={loading || voiceBusy}
          >
            New Chat
          </Button>

          <Typography
            variant="subtitle2"
            color="text.secondary"
            mt={5}
          >
            Your Preferences
          </Typography>

          <Stack spacing={2} mt={2}>
            <Chip
              label={profile?.diet || "—"}
              color="success"
              variant="outlined"
            />

            <Typography variant="body2">
              Allergens:{" "}
              {profile?.allergens?.join(", ") || "None"}
            </Typography>

            <Typography variant="body2">
              Budget: {currency(profile?.budget)}
            </Typography>

            <Typography variant="body2">
              Powered by Groq + MCP
            </Typography>
          </Stack>
        </Box>

        {/* CHAT SECTION */}

        <Box className="chat-section">
          <Box className="chat-header">
            <Avatar
              sx={{ bgcolor: "primary.main" }}
            >
              <AutoAwesomeIcon />
            </Avatar>

            <Box>
              <Typography fontWeight={700}>
                Genie
              </Typography>

              <Typography
                variant="body2"
                color="text.secondary"
              >
                AI Food Ordering Assistant
              </Typography>
            </Box>
          </Box>

          <Box className="chat-messages">

            {error && (
              <Alert
                severity="error"
                onClose={() => setError("")}
              >
                {error}
              </Alert>
            )}

            {messages.length === 0 && (
              <Box className="welcome-section">
                <AutoAwesomeIcon
                  sx={{
                    fontSize: 65,
                    color: "primary.main",
                  }}
                />

                <Typography variant="h3" fontWeight={800}>
                  What are you craving?
                </Typography>

                <Typography color="text.secondary">
                  Tell Genie what you want to eat.
                </Typography>

                <Box className="suggestions">
                  {suggestions.map((item) => (
                    <Button
                      key={item}
                      variant="outlined"
                      disabled={loading || voiceBusy}
                      onClick={() => sendMessage(item)}
                    >
                      {item}
                    </Button>
                  ))}
                </Box>
              </Box>
            )}

            {messages.map((item, index) => (
              <Box
                key={index}
                className={
                  item.role === "user"
                    ? "user-message"
                    : "assistant-message"
                }
              >
                {item.role === "assistant" && (
                  <Stack
                    direction="row"
                    alignItems="center"
                    spacing={1}
                    mb={1}
                  >
                    <AutoAwesomeIcon color="primary" />

                    <Typography fontWeight={700}>
                      Genie
                    </Typography>
                  </Stack>
                )}

                {item.toolCalls?.length > 0 && (
                  <Paper
                    variant="outlined"
                    className="tool-trace"
                  >
                    <Typography
                      variant="subtitle2"
                      fontWeight={700}
                      mb={1}
                    >
                      MCP Tool Execution
                    </Typography>

                    {item.toolCalls.map((tool, i) => (
                      <Stack
                        key={i}
                        direction="row"
                        justifyContent="space-between"
                        alignItems="center"
                        spacing={1}
                        mb={1}
                      >
                        <Typography variant="body2">
                          {tool.tool.replaceAll("_", " ")}
                        </Typography>

                        {tool.running ? (
                          <Stack direction="row" alignItems="center" spacing={1}>
                            <CircularProgress size={14} />
                            <Typography variant="caption">Running</Typography>
                          </Stack>
                        ) : (
                          <Chip
                            size="small"
                            color={tool.success ? "success" : "error"}
                            label={tool.interrupted ? "Interrupted" : tool.success ? "Completed" : "Failed"}
                          />
                        )}
                      </Stack>
                    ))}
                  </Paper>
                )}

                <Typography
                  sx={{ whiteSpace: "pre-wrap" }}
                >
                  {item.content}
                </Typography>
                {item.role === "assistant" && !item.streaming && (
                  <VoiceReply text={item.content} disabled={voiceBusy} />
                )}
                {item.streaming && (
                  <Stack role="status" direction="row" alignItems="center" spacing={1}>
                    <CircularProgress size={14} />
                    <Typography variant="caption">
                      {item.content ? "Writing a draft…" : "Working on your request…"}
                    </Typography>
                  </Stack>
                )}
              </Box>
            ))}

            {/* ORDER PREVIEW */}

            {preview && (
              <Paper
                className="preview-card"
                variant="outlined"
              >
                <Typography
                  variant="h6"
                  fontWeight={700}
                  mb={2}
                >
                  Review Your Order
                </Typography>

                {(
                  preview.items ||
                  cart?.items ||
                  []
                ).map((item) => (
                  <Stack
                    direction="row"
                    justifyContent="space-between"
                    key={item.dish_id}
                    mb={1}
                  >
                    <Typography>
                      {item.quantity} × {item.dish_name}
                    </Typography>

                    <Typography>
                      {currency(item.subtotal)}
                    </Typography>
                  </Stack>
                ))}

                <Typography mt={2}>
                  Deliver to: {profile?.address}
                </Typography>

                <Typography>
                  Estimated delivery:{" "}
                  {preview.delivery_eta ??
                    cart?.delivery_eta} min
                </Typography>

                <Typography
                  variant="h5"
                  fontWeight={800}
                  color="primary.main"
                  mt={2}
                >
                  Total: {currency(preview.total_amount)}
                </Typography>

                {preview.requires_extra_confirmation && (
                  <Alert severity="warning" sx={{ mt: 2 }}>
                    Orders above ₹2,000 require
                    an additional confirmation.
                  </Alert>
                )}

                <Stack direction="row" spacing={2} mt={3}>
                  <Button
                    variant="contained"
                    disabled={loading || voiceBusy}
                    onClick={() => sendMessage("yes")}
                  >
                    {preview.approval_stage === 2 ? "Confirm again and place order" : "Yes, Confirm"}
                  </Button>

                  <Button
                    variant="outlined"
                    disabled={loading || voiceBusy}
                    onClick={() => sendMessage("no")}
                  >
                    Not Now
                  </Button>
                </Stack>
              </Paper>
            )}

            {/* ORDER TRACKING */}

            {order && (
              <Paper
                className="preview-card"
                variant="outlined"
              >
                <Typography variant="h6" fontWeight={700}>
                  Order Tracking
                </Typography>

                <Typography variant="body2" mt={1}>
                  Order ID: {order.order_id}
                </Typography>

                <Chip
                  label={order.status || "PLACED"}
                  color={
                    order.status === "DELIVERED"
                      ? "success"
                      : order.status === "CANCELLED"
                        ? "error"
                        : "primary"
                  }
                  sx={{ mt: 2 }}
                />

                <Typography mt={2}>
                  Total: {currency(order.total_amount)}
                </Typography>

                <Typography>
                  Estimated delivery:{" "}
                  {order.delivery_eta} min
                </Typography>

                {order.can_cancel && (
                  <Button
                    color="error"
                    variant="outlined"
                    disabled={loading || voiceBusy}
                    onClick={cancelOrder}
                    sx={{ mt: 2 }}
                  >
                    Cancel Order
                  </Button>
                )}
              </Paper>
            )}

            <div ref={chatEndRef} />
          </Box>

          <Box className="voice-note">
            <Typography variant="caption" color="text.secondary">
              Voice clips go to Groq for transcription. Review the text before sending.
            </Typography>
            <Typography role="status" variant="caption" display="block">{voiceNotice}</Typography>
          </Box>

          <Box
            component="form"
            className="message-input"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
          >
            <TextField
              fullWidth
              multiline
              maxRows={4}
              onKeyDown={event => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  sendMessage();
                }
              }}
              placeholder="Ask Genie in English, Hindi or Hinglish"
              value={message}
              onChange={(e) =>
                setMessage(e.target.value)
              }
              disabled={loading || voiceBusy}
              size="small"
            />

            <VoiceInput
              disabled={loading}
              onBusy={setVoiceBusy}
              onNotice={setVoiceNotice}
              onTranscript={text => setMessage(old => [old.trim(), text].filter(Boolean).join(" "))}
            />
            <IconButton
              aria-label="Send message"
              type="submit"
              color="primary"
              disabled={loading || voiceBusy || !message.trim()}
            >
              <SendIcon />
            </IconButton>
          </Box>
        </Box>

        {/* CART SECTION */}

        <CartPanel
          cart={cart}
          loading={loading || voiceBusy}
          onPreview={() =>
            sendMessage("Preview my current cart")
          }
          onClear={() =>
            sendMessage("Clear my cart")
          }
        />
      </Box>

      {/* PROFILE DIALOG */}

      <Dialog
        open={profileOpen}
        onClose={() => setProfileOpen(false)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>Edit Profile</DialogTitle>

        <DialogContent>
          <Alert severity="info" sx={{ mb: 3 }}>
            Changing your profile resets your current
            cart and invalidates previous order previews.
          </Alert>

          {editedProfile && (
            <ProfileFields
              profile={editedProfile}
              setProfile={setEditedProfile}
            />
          )}
        </DialogContent>

        <DialogActions>
          <Button onClick={() => setProfileOpen(false)}>
            Cancel
          </Button>

          <Button
            variant="contained"
            onClick={saveProfile}
          >
            Save Changes
          </Button>
        </DialogActions>
      </Dialog>

      {/* ORDER HISTORY DIALOG */}

      <Dialog
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>Order History</DialogTitle>

        <DialogContent>
          <Stack spacing={2}>
            {orderHistory.length === 0 && (
              <Typography>
                No previous orders.
              </Typography>
            )}

            {orderHistory.map((item) => (
              <Paper
                key={item.order_id}
                variant="outlined"
                sx={{ p: 2 }}
              >
                <Typography fontWeight={700}>
                  {currency(item.total_amount)}
                </Typography>

                <Typography variant="body2">
                  {item.items?.map((dish) =>
                    `${dish.dish_name} × ${dish.quantity}`
                  ).join(", ")}
                </Typography>

                <Chip
                  label={item.status}
                  size="small"
                  sx={{ mt: 1 }}
                />

                <Button
                  onClick={() => {
                    setTrackingAttempt(count => count + 1);
                    setOrder(item);
                    setHistoryOpen(false);
                  }}
                >
                  Track Order
                </Button>
              </Paper>
            ))}
          </Stack>
        </DialogContent>

        <DialogActions>
          <Button onClick={() => setHistoryOpen(false)}>
            Close
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

export default App;
