import { Container, Typography, Button, Stack } from "@mui/material";
import axios from "axios";
import { useState } from "react";

function App() {
  const [message, setMessage] = useState("");

  const checkBackend = async () => {
    try {
      const response = await axios.get("http://127.0.0.1:8000/");
      setMessage(response.data.message);
    } catch (error) {
      setMessage("Backend connection failed");
    }
  };

  return (
    <Container maxWidth="sm" sx={{ mt: 10 }}>
      <Stack spacing={3} alignItems="center">

        <Typography variant="h3" fontWeight="bold" color="#F97316">
          Twiggy Genie
        </Typography>

        <Typography variant="h6">
          Your AI-powered food ordering assistant
        </Typography>

        <Button
          variant="contained"
          onClick={checkBackend}
          sx={{ backgroundColor: "#F97316" }}
        >
          Test Backend Connection
        </Button>

        <Typography>{message}</Typography>

      </Stack>
    </Container>
  );
}

export default App;