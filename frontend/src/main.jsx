import ReactDOM from "react-dom/client";

import {
  ThemeProvider,
  createTheme,
  CssBaseline,
} from "@mui/material";

import App from "./App";

const theme = createTheme({
  palette: {
    primary: {
      main: "#E85D04",
    },

    secondary: {
      main: "#7C4D35",
    },

    background: {
      default: "#F8F5F0",
      paper: "#FFFDF9",
    },

    text: {
      primary: "#29221C",
      secondary: "#75685D",
    },
  },

  typography: {
    fontFamily:
      "Inter, Arial, sans-serif",

    button: {
      textTransform: "none",
      fontWeight: 700,
    },
  },

  shape: {
    borderRadius: 12,
  },
});

ReactDOM.createRoot(
  document.getElementById("root")
).render(
  <ThemeProvider theme={theme}>
    <CssBaseline />

    <App />
  </ThemeProvider>
);