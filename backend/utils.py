import math


AVERAGE_DELIVERY_SPEED = 25


# Calculate distance between two coordinates
def calculate_distance(lat1, lng1, lat2, lng2):

    earth_radius = 6371

    lat1 = math.radians(lat1)
    lng1 = math.radians(lng1)

    lat2 = math.radians(lat2)
    lng2 = math.radians(lng2)

    delta_lat = lat2 - lat1
    delta_lng = lng2 - lng1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lng / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    c = 2 * math.asin(math.sqrt(a))

    return earth_radius * c


# Calculate estimated delivery time
def calculate_eta(prep_minutes, distance_km):

    travel_minutes = (
        distance_km / AVERAGE_DELIVERY_SPEED
    ) * 60

    return math.ceil(prep_minutes + travel_minutes)