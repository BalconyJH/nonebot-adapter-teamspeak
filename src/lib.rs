//! Python owns reconnection and dispatch. Each Session owns one UDP connection.
use pyo3::exceptions::{PyConnectionError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3_async_runtimes::tokio::future_into_py;
use std::sync::Arc;
use tokio::sync::{Mutex, broadcast};
use tsclient_rs::{Client, ClientOptions, ClientsMoveOptions, Error, Event, TextMessage};

fn translate(error: Error) -> PyErr {
    match error {
        Error::ServerError { .. } => PyRuntimeError::new_err(error.to_string()),
        Error::CommandTimeout { .. } => PyConnectionError::new_err("TeamSpeak command timed out"),
        Error::InvalidIdentity(_) => PyValueError::new_err("invalid TeamSpeak identity"),
        _ => PyConnectionError::new_err(error.to_string()),
    }
}

#[pyfunction]
fn escape(value: &str) -> String {
    tsclient_rs::escape(value).0
}

#[pyfunction]
fn unescape(value: &str) -> String {
    tsclient_rs::unescape(value)
}

#[pyfunction]
fn generate_identity(py: Python<'_>, level: i32) -> PyResult<String> {
    if !(0..=20).contains(&level) {
        return Err(PyValueError::new_err("security level must be 0..20"));
    }
    Ok(py.detach(|| tsclient_rs::generate_identity(level).to_string()))
}

type Incoming = Result<(u64, TextMessage), String>;

#[pyclass(frozen, module = "nonebot.adapters.teamspeak._native")]
struct Session {
    client: Arc<Client>,
    inbox: Arc<Mutex<broadcast::Receiver<Incoming>>>,
    pinned_channel: Option<u64>,
}

#[pyfunction]
#[pyo3(signature = (identity, address, nickname, server_password=None, channel_id=None, channel_password=None, server_token=None))]
#[allow(clippy::too_many_arguments)]
fn connect(
    py: Python<'_>,
    identity: String,
    address: String,
    nickname: String,
    server_password: Option<String>,
    channel_id: Option<u64>,
    channel_password: Option<String>,
    server_token: Option<String>,
) -> PyResult<Bound<'_, PyAny>> {
    let identity = tsclient_rs::identity_from_string(&identity).map_err(translate)?;
    if identity.offset < 0 || p256::SecretKey::from_slice(&identity.private_key).is_err() {
        return Err(PyValueError::new_err("invalid TeamSpeak identity"));
    }
    future_into_py(py, async move {
        let options = ClientOptions {
            server_password,
            privilege_key: server_token,
            default_channel: channel_id.map(|id| format!("/{id}")),
            default_channel_password: channel_password.clone(),
            ..Default::default()
        };
        let mut client = Client::new(identity, address, nickname, options);
        let (tx, rx) = broadcast::channel(256);
        let closed = tx.clone();
        client.on_disconnected(Arc::new(move |event| {
            if let Event::Disconnected(ev) = event {
                let cause = ev
                    .error
                    .map_or_else(|| "disconnected".into(), |e| e.to_string());
                let _ = closed.send(Err(cause));
            }
        }));

        client.connect().await.map_err(translate)?;
        client.wait_view_ready(None).await.map_err(translate)?;
        // Some servers silently put the client in the lobby instead.
        if let Some(id) = channel_id.filter(|&id| id != client.channel_id()) {
            let opts = ClientsMoveOptions {
                password: channel_password,
                ..Default::default()
            };
            if let Err(e) = client.move_clients(&[client.client_id()], id, &opts).await {
                let _ = client.disconnect().await;
                return Err(translate(e));
            }
        }
        if client.channel_id() == 0 || channel_id.is_some_and(|id| client.channel_id() != id) {
            let _ = client.disconnect().await;
            return Err(PyConnectionError::new_err(
                "could not confirm TeamSpeak channel",
            ));
        }

        let client = Arc::new(client);
        let weak = Arc::downgrade(&client);
        client.on_text_message(Arc::new(move |event| {
            if let (Event::TextMessage(msg), Some(client)) = (event, weak.upgrade()) {
                let _ = tx.send(Ok((client.channel_id(), msg)));
            }
        }));
        Ok(Session {
            client,
            inbox: Arc::new(Mutex::new(rx)),
            pinned_channel: channel_id,
        })
    })
}

#[pymethods]
impl Session {
    #[getter]
    fn client_id(&self) -> i32 {
        self.client.client_id()
    }

    #[getter]
    fn channel_id(&self) -> u64 {
        self.client.channel_id()
    }

    #[getter]
    fn uid(&self) -> String {
        self.client.uid()
    }

    #[getter]
    fn server_version(&self) -> String {
        self.client.server_capabilities().version
    }

    #[getter]
    fn nickname(&self) -> String {
        self.client.current_nickname()
    }

    fn channel_clients(&self) -> Vec<(i32, String, Option<String>)> {
        self.client
            .clients_in(self.client.channel_id())
            .into_iter()
            .map(|c| (c.id, c.nickname, c.uid))
            .collect()
    }

    fn channels(&self) -> Vec<(u64, u64, String)> {
        self.client
            .channels()
            .into_iter()
            .map(|c| (c.id, c.parent_id, c.name))
            .collect()
    }

    fn recv<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let inbox = self.inbox.clone();
        future_into_py(py, async move {
            let (channel_id, msg) = inbox
                .lock()
                .await
                .recv()
                .await
                .map_err(|e| PyConnectionError::new_err(e.to_string()))?
                .map_err(PyConnectionError::new_err)?;
            Ok((
                channel_id,
                msg.target_mode,
                msg.invoker_id,
                msg.invoker_uid,
                msg.invoker_name,
                msg.message,
            ))
        })
    }

    fn send_channel<'py>(
        &self,
        py: Python<'py>,
        channel_id: u64,
        text: String,
    ) -> PyResult<Bound<'py, PyAny>> {
        if self.pinned_channel.is_some_and(|id| id != channel_id) {
            return Err(PyRuntimeError::new_err("outside the configured channel"));
        }
        let client = self.client.clone();
        future_into_py(py, async move {
            if channel_id == 0 || client.channel_id() != channel_id {
                return Err(PyRuntimeError::new_err("channel changed before send"));
            }
            client.send_channel_message(&text).await.map_err(translate)
        })
    }

    #[pyo3(signature = (client_id, text, uid=None))]
    fn send_private<'py>(
        &self,
        py: Python<'py>,
        client_id: i32,
        text: String,
        uid: Option<String>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let client = self.client.clone();
        future_into_py(py, async move {
            if let (Some(expected), Some(actual)) =
                (uid, client.client(client_id).and_then(|c| c.uid))
                && expected != actual
            {
                return Err(PyRuntimeError::new_err("private message recipient changed"));
            }
            client
                .send_private_message(client_id, &text)
                .await
                .map_err(translate)
        })
    }

    fn command<'py>(&self, py: Python<'py>, command: String) -> PyResult<Bound<'py, PyAny>> {
        let client = self.client.clone();
        future_into_py(py, async move {
            client
                .exec_command_with_response(&command, 10_000)
                .await
                .map_err(translate)
        })
    }

    fn close<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        let client = self.client.clone();
        future_into_py(
            py,
            async move { client.disconnect().await.map_err(translate) },
        )
    }
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Session>()?;
    module.add_function(wrap_pyfunction!(escape, module)?)?;
    module.add_function(wrap_pyfunction!(unescape, module)?)?;
    module.add_function(wrap_pyfunction!(generate_identity, module)?)?;
    module.add_function(wrap_pyfunction!(connect, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_out_of_range_security_levels() {
        Python::initialize();
        Python::attach(|py| {
            for level in [-1, 21] {
                let err = generate_identity(py, level).unwrap_err();
                assert!(err.is_instance_of::<PyValueError>(py));
            }
        });
    }

    #[test]
    fn generated_identity_round_trips() {
        Python::initialize();
        Python::attach(|py| {
            let encoded = generate_identity(py, 0).unwrap();
            let identity = tsclient_rs::identity_from_string(&encoded).unwrap();
            assert!(identity.offset >= 0);
            assert!(p256::SecretKey::from_slice(&identity.private_key).is_ok());
        });
    }
}
