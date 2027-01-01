// Marca a academia no mapa. O ponto só vale depois de "Confirmar ponto".
(() => {
  const modal = document.getElementById('map-modal');
  if (!modal) return;

  const getField = (name) => document.getElementById(`id_${name}`);
  const latitude = getField('latitude');
  const longitude = getField('longitude');
  const status = document.getElementById('map-status');
  const clearButton = document.getElementById('map-clear');
  const searchForm = document.getElementById('map-search');
  const searchInput = searchForm.querySelector('input');
  const results = document.getElementById('map-results');
  const message = document.getElementById('map-message');
  const confirmButton = document.getElementById('map-confirm');
  const HINT = gettext('Toque no mapa ou arraste o marcador até a academia.');
  const BRAZIL = [-14.2, -51.9];
  let map;
  let marker;

  const showStatus = () => {
    status.textContent = latitude.value ? status.dataset.set : status.dataset.empty;
    clearButton.hidden = !latitude.value;
  };

  const place = (point, zoom) => {
    if (marker) marker.setLatLng(point);
    else marker = L.marker(point, { draggable: true }).addTo(map);
    if (zoom) map.setView(point, zoom);
    confirmButton.disabled = false;
    message.textContent = HINT;
  };

  const createMap = () => {
    L.Icon.Default.imagePath = modal.dataset.iconUrl;
    map = L.map('map-canvas').setView(BRAZIL, 4);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      // O OpenStreetMap recusa pedidos que não dizem de que site vêm.
      referrerPolicy: 'strict-origin-when-cross-origin',
    }).addTo(map);
    map.on('click', (event) => place(event.latlng));
  };

  const fetchPlaces = async (query) => {
    const response = await fetch(`${modal.dataset.searchUrl}?${new URLSearchParams({ q: query })}`);
    if (!response.ok) throw new Error(response.status);
    return (await response.json()).places;
  };

  const showPlaces = (places) => {
    results.replaceChildren(...places.map((item) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'list-group-item list-group-item-action';
      button.textContent = item.name;
      button.addEventListener('click', () => {
        results.replaceChildren();
        place([Number(item.lat), Number(item.lng)], 17);
      });
      return button;
    }));
  };

  const search = async (query) => {
    message.textContent = gettext('Buscando…');
    results.replaceChildren();
    try {
      const places = await fetchPlaces(query);
      message.textContent = places.length ? gettext('Escolha um resultado.') : `${gettext('Endereço não encontrado.')} ${HINT}`;
      showPlaces(places);
    } catch {
      message.textContent = `${gettext('Não foi possível buscar agora.')} ${HINT}`;
    }
  };

  // Abre já na rua ou, se ela não for encontrada, na cidade do formulário.
  const openAtAddress = async () => {
    const city = [getField('city').value, getField('state').value].filter(Boolean).join(', ');
    const street = [getField('street').value, getField('number').value].filter(Boolean).join(', ');
    message.textContent = HINT;
    if (!city) return;
    try {
      const [found] = street ? await fetchPlaces(`${street}, ${city}`) : [];
      if (found) {
        if (!marker) place([Number(found.lat), Number(found.lng)], 17);
        return;
      }
      const [town] = await fetchPlaces(city);
      if (town && !marker) map.setView([Number(town.lat), Number(town.lng)], 13);
    } catch {
      message.textContent = HINT;
    }
  };

  modal.addEventListener('shown.bs.modal', () => {
    if (!map) createMap();
    map.invalidateSize();
    results.replaceChildren();
    if (latitude.value) {
      place([Number(latitude.value), Number(longitude.value)], 17);
      return;
    }
    marker?.remove();
    marker = undefined;
    confirmButton.disabled = true;
    openAtAddress();
  });

  searchForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const query = searchInput.value.trim();
    if (query.length < 3) message.textContent = gettext('Digite pelo menos 3 letras.');
    else search(query);
  });

  document.getElementById('map-gps').addEventListener('click', () => {
    const fail = () => {
      message.textContent = `${gettext('Não foi possível usar a sua localização.')} ${HINT}`;
    };
    if (!navigator.geolocation) {
      fail();
      return;
    }
    message.textContent = gettext('Obtendo a sua localização…');
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => place([coords.latitude, coords.longitude], 17),
      fail,
      { enableHighAccuracy: true, timeout: 10000 },
    );
  });

  confirmButton.addEventListener('click', () => {
    const point = marker.getLatLng().wrap();
    latitude.value = point.lat.toFixed(6);
    longitude.value = point.lng.toFixed(6);
    showStatus();
    bootstrap.Modal.getOrCreateInstance(modal).hide();
  });

  clearButton.addEventListener('click', () => {
    latitude.value = '';
    longitude.value = '';
    showStatus();
  });

  showStatus();
})();
