import {
  Box,
  Typography,
  Stack,
  Chip,
  Divider,
  Button,
} from "@mui/material";

import ShoppingCartIcon from
  "@mui/icons-material/ShoppingCart";

const currency = (amount) =>
  `₹${Number(amount || 0).toFixed(2)}`;

export default function CartPanel({
  cart,
  onPreview,
  onClear,
  loading,
}) {
  const items = cart?.items || [];

  return (
    <Box className="cart-panel">
      <Stack spacing={3}>
        <Stack direction="row" alignItems="center" spacing={1}>
          <ShoppingCartIcon color="primary" />

          <Typography variant="h6" fontWeight={700}>
            Your Cart
          </Typography>

          <Chip
            label={cart?.total_quantity || 0}
            size="small"
          />
        </Stack>

        <Divider />

        {items.length === 0 && (
          <Box textAlign="center" py={5}>
            <ShoppingCartIcon
              sx={{
                fontSize: 60,
                color: "text.disabled",
              }}
            />

            <Typography color="text.secondary">
              Your cart is empty
            </Typography>
          </Box>
        )}

        {items.map((item) => (
          <Box
            className="cart-item"
            key={item.dish_id}
          >
            <Typography fontWeight={700}>
              {item.dish_name}
            </Typography>

            <Typography
              variant="body2"
              color="text.secondary"
            >
              {item.restaurant_name}
            </Typography>

            <Stack
              direction="row"
              justifyContent="space-between"
              mt={1}
            >
              <Typography variant="body2">
                Qty: {item.quantity}
              </Typography>

              <Typography fontWeight={700}>
                {currency(item.subtotal)}
              </Typography>
            </Stack>

            <Chip
              label={item.veg_type}
              size="small"
              color={
                item.veg_type === "veg"
                  ? "success"
                  : "default"
              }
              sx={{ mt: 1 }}
            />
          </Box>
        ))}

        <Divider />

        <Stack
          direction="row"
          justifyContent="space-between"
        >
          <Typography>Budget</Typography>

          <Typography>
            {currency(cart?.budget_limit)}
          </Typography>
        </Stack>

        <Stack
          direction="row"
          justifyContent="space-between"
        >
          <Typography>Remaining budget</Typography>

          <Typography color="success.main">
            {currency(cart?.remaining_budget)}
          </Typography>
        </Stack>

        <Stack
          direction="row"
          justifyContent="space-between"
        >
          <Typography>Delivery ETA</Typography>

          <Typography>
            {cart?.delivery_eta || 0} min
          </Typography>
        </Stack>

        <Divider />

        <Stack
          direction="row"
          justifyContent="space-between"
        >
          <Typography variant="h6">
            Total
          </Typography>

          <Typography
            variant="h5"
            fontWeight={800}
            color="primary.main"
          >
            {currency(cart?.total_amount)}
          </Typography>
        </Stack>

        <Button
          variant="contained"
          disabled={!items.length || loading}
          onClick={onPreview}
        >
          Review Order
        </Button>

        <Button
          color="error"
          disabled={!items.length || loading}
          onClick={onClear}
        >
          Clear Cart
        </Button>
      </Stack>
    </Box>
  );
}