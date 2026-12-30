package com.hrmai.app.feature.chatbot

import com.squareup.moshi.JsonClass
import okhttp3.MultipartBody
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * API Chatbot HR — đối chiếu client/src/features/chatbot/services.js và
 * server/app/blueprints/chat/routes.py:
 *  - GET  chat/models -> { defaultModel, configuredModel, models: [...] }
 *  - POST chat/ask { question, model? } (hoặc multipart kèm file) ->
 *    { answer, sources, mode, retrieval_mode, action, model_used }.
 *  - POST chat/actions/execute { type, payload } -> { result_text,
 *    leave_request }; lỗi nghiệp vụ giữ nguyên envelope của leave.
 *  - GET chat/history?page=&limit= -> { data: [...], meta }.
 *  - POST kb/documents (multipart) -> nạp tài liệu vào Kho tri thức (HR/Admin).
 */
@JsonClass(generateAdapter = false)
data class AskRequest(
    val question: String,
    val model: String? = null,
    val effort: String? = null,
)

interface ChatApi {
    @GET("chat/models")
    suspend fun models(): ResponseBody

    @POST("chat/ask")
    suspend fun ask(@Body body: AskRequest): ResponseBody

    @Multipart
    @POST("chat/ask")
    suspend fun askMultipart(
        @Part("question") question: RequestBody,
        @Part("model") model: RequestBody?,
        @Part("effort") effort: RequestBody?,
        @Part file: MultipartBody.Part,
    ): ResponseBody

    @Multipart
    @POST("kb/documents")
    suspend fun uploadKbDocument(
        @Part file: MultipartBody.Part,
        @Part("title") title: RequestBody? = null,
    ): ResponseBody

    @POST("chat/actions/execute")
    suspend fun executeAction(@Body body: RequestBody): ResponseBody

    @GET("chat/history")
    suspend fun history(
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 30,
    ): ResponseBody

    @GET("chat/export")
    suspend fun exportPreview(
        @Query("dataset") dataset: String,
        @Query("format") format: String,
        @Query("inline") inline: Int = 1,
        @Query("month") month: Int? = null,
        @Query("year") year: Int? = null,
    ): ResponseBody

    @GET("chat/memories")
    suspend fun memories(): ResponseBody

    @POST("chat/memories")
    suspend fun addMemory(@Body body: RequestBody): ResponseBody

    @DELETE("chat/memories/{id}")
    suspend fun deleteMemory(@Path("id") id: Int): ResponseBody

    @DELETE("chat/memories")
    suspend fun clearMemories(): ResponseBody
}
