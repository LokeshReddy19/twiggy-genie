import {
  Stack,
  TextField,
  MenuItem,
} from "@mui/material";

const cities = [
  "Hyderabad",
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Chennai",
  "Pune",
];

const diets = [
  { value: "veg", label: "Vegetarian" },
  { value: "nonveg", label: "Non-Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
];

export default function ProfileFields({
  profile,
  setProfile,
}) {
  const updateField = (field, value) => {
    setProfile((old) => ({
      ...old,
      [field]: value,
      ...(field === "city"
        ? { lat: null, lng: null }
        : {}),
    }));
  };

  return (
    <Stack spacing={2}>
      <TextField
        select
        label="City"
        value={profile.city}
        onChange={(e) =>
          updateField("city", e.target.value)
        }
        fullWidth
      >
        {cities.map((city) => (
          <MenuItem key={city} value={city}>
            {city}
          </MenuItem>
        ))}
      </TextField>

      <TextField
        label="Delivery Address"
        value={profile.address}
        onChange={(e) =>
          updateField("address", e.target.value)
        }
        required
        fullWidth
        multiline
      />

      <TextField
        select
        label="Diet Preference"
        value={profile.diet}
        onChange={(e) =>
          updateField("diet", e.target.value)
        }
        fullWidth
      >
        {diets.map((diet) => (
          <MenuItem
            key={diet.value}
            value={diet.value}
          >
            {diet.label}
          </MenuItem>
        ))}
      </TextField>

      <TextField
        label="Allergies"
        placeholder="peanut, milk, gluten"
        value={profile.allergens}
        onChange={(e) =>
          updateField("allergens", e.target.value)
        }
        helperText="Separate allergens using commas"
        fullWidth
      />

      <TextField
        label="Default Budget (₹)"
        type="number"
        value={profile.budget}
        onChange={(e) =>
          updateField("budget", e.target.value)
        }
        slotProps={{
          htmlInput: { min: 1 },
        }}
        required
        fullWidth
      />
    </Stack>
  );
}