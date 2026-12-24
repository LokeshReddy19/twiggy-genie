import { useState } from "react";

import {
  Alert,
  Box,
  Button,
  Paper,
  Stack,
  TextField,
  Typography,
  CircularProgress,
} from "@mui/material";

import RestaurantMenuIcon from
  "@mui/icons-material/RestaurantMenu";

import ProfileFields from "./ProfileFields";
import api from "../api";

export default function Auth({ onLogin }) {
  const [signup, setSignup] = useState(false);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [profile, setProfile] = useState({
    city: "Hyderabad",
    address: "",
    diet: "veg",
    allergens: "",
    budget: 500,
  });

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (loading) return;
    setLoading(true);
    setError("");

    try {
      let response;

      if (signup) {
        response = await api.post(
          "/api/auth/signup",
          {
            name,
            email,
            password,
            profile: {
              ...profile,
              budget: Number(profile.budget),
              allergens: profile.allergens
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
            },
          }
        );
      } else {
        response = await api.post(
          "/api/auth/login",
          {
            email,
            password,
          }
        );
      }

      onLogin(response.data.token);

    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        typeof detail === "string"
          ? detail
          : "Authentication failed. Check your details."
      );

    } finally {
      setLoading(false);
    }
  };

  return (
    <Box className="auth-container">
      <Paper className="auth-card" elevation={0}>
        <Stack spacing={3}>
          <Box textAlign="center">
            <RestaurantMenuIcon
              sx={{
                fontSize: 48,
                color: "primary.main",
              }}
            />

            <Typography variant="h3" fontWeight={800}>
              Twiggy Genie
            </Typography>

            <Typography color="text.secondary">
              Your personal AI food ordering assistant
            </Typography>
          </Box>

          <Typography variant="h5" fontWeight={700}>
            {signup ? "Create an account" : "Welcome back"}
          </Typography>

          {error && (
            <Alert severity="error">{error}</Alert>
          )}

          <Box component="form" onSubmit={handleSubmit}>
            <Stack spacing={2}>
              {signup && (
                <TextField
                  label="Full Name"
                  value={name}
                  onChange={(e) =>
                    setName(e.target.value)
                  }
                  required
                  fullWidth
                />
              )}

              <TextField
                label="Email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) =>
                  setEmail(e.target.value)
                }
                required
                fullWidth
              />

              <TextField
                label="Password"
                type="password"
                autoComplete={signup ? "new-password" : "current-password"}
                value={password}
                onChange={(e) =>
                  setPassword(e.target.value)
                }
                required
                fullWidth
              />

              {signup && (
                <ProfileFields
                  profile={profile}
                  setProfile={setProfile}
                />
              )}

              <Button
                type="submit"
                variant="contained"
                size="large"
                disabled={loading}
              >
                {loading ? (
                  <CircularProgress size={22} />
                ) : signup ? (
                  "Create Account"
                ) : (
                  "Login"
                )}
              </Button>
            </Stack>
          </Box>

          <Button
            onClick={() => {
              setSignup(!signup);
              setError("");
            }}
            disabled={loading}
          >
            {signup
              ? "Already registered? Login"
              : "New user? Create an account"}
          </Button>
        </Stack>
      </Paper>
    </Box>
  );
}
